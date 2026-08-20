"""
REST API for VendorFlow.

A single OnboardingRequestViewSet exposes the required endpoints:
    GET    /api/requests/                list onboarding requests
    GET    /api/requests/{id}/           retrieve one request (full detail)
    POST   /api/requests/                create a request (+ supplier, checklist, reviews)
    POST   /api/requests/{id}/transition/   progress the workflow (guarded)
    POST   /api/requests/{id}/reviews/{rid}/complete/  complete one review
    POST   /api/requests/{id}/decision/     record an approval decision
    POST   /api/requests/{id}/verify/       run (background) company verification
    POST   /api/requests/{id}/ai-review/    generate (background) AI summary
    GET    /api/requests/{id}/activity/     the audit trail

The viewset stays thin: workflow rules live in workflow.py, permissions in
permissions.py, and external/AI/risk logic in services/.
"""
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response

from . import workflow
from .models import (
    ActivityEvent,
    Decision,
    DocumentType,
    OnboardingRequest,
    Review,
    ReviewOutcome,
    ReviewStatus,
    ReviewType,
    Stage,
    Supplier,
)
from .permissions import CanCompleteReview, CanDecide, IsRequesterOrStaff
from .serializers import (
    ActivityEventSerializer,
    ApprovalDecisionSerializer,
    CreateOnboardingRequestSerializer,
    OnboardingRequestDetailSerializer,
    OnboardingRequestListSerializer,
    ReviewSerializer,
)
from .services import risk
from .tasks import generate_ai_review, run_company_verification

# The standard onboarding document checklist for a new supplier.
DEFAULT_DOCUMENTS = [
    (DocumentType.REGISTRATION, True),
    (DocumentType.INSURANCE, True),
    (DocumentType.BANK_DETAILS, True),
    (DocumentType.TAX_INFO, True),
    (DocumentType.COMPLIANCE_QUESTIONNAIRE, False),
]


class OnboardingRequestViewSet(viewsets.ModelViewSet):
    queryset = (
        OnboardingRequest.objects.select_related("supplier", "created_by")
        .prefetch_related("documents", "reviews", "activity", "decisions")
        .all()
    )
    permission_classes = [IsRequesterOrStaff]
    http_method_names = ["get", "post", "head", "options"]

    def get_serializer_class(self):
        if self.action == "list":
            return OnboardingRequestListSerializer
        if self.action == "create":
            return CreateOnboardingRequestSerializer
        return OnboardingRequestDetailSerializer

    # -- create ------------------------------------------------------------
    def create(self, request, *args, **kwargs):
        serializer = CreateOnboardingRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        supplier = Supplier.objects.create(
            legal_name=data["legal_name"],
            supplier_type=data["supplier_type"],
            registration_number=data.get("registration_number", ""),
            primary_contact_name=data.get("primary_contact_name", ""),
            primary_contact_email=data.get("primary_contact_email", ""),
        )
        onboarding = OnboardingRequest.objects.create(
            supplier=supplier,
            requesting_department=data["requesting_department"],
            business_reason=data["business_reason"],
            estimated_annual_spend=data["estimated_annual_spend"],
            created_by=request.user,
        )
        # Seed the document checklist and the three reviews.
        for doc_type, mandatory in DEFAULT_DOCUMENTS:
            onboarding.documents.create(document_type=doc_type, is_mandatory=mandatory)
        for review_type in ReviewType.values:
            onboarding.reviews.create(review_type=review_type)

        ActivityEvent.objects.create(
            request=onboarding, actor=request.user, event_type="created",
            description=f"Onboarding request created for {supplier.legal_name}.",
        )
        risk.apply_risk(onboarding)

        out = OnboardingRequestDetailSerializer(onboarding, context=self.get_serializer_context())
        return Response(out.data, status=status.HTTP_201_CREATED)

    # -- workflow transition ----------------------------------------------
    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        obj = self.get_object()
        target = request.data.get("target")
        if target not in Stage.values:
            raise ValidationError({"target": f"Must be one of {Stage.values}."})
        try:
            workflow.transition(obj, target, actor=request.user)
        except workflow.InvalidTransition as exc:
            raise ValidationError({"detail": str(exc)})
        risk.apply_risk(obj)
        return Response(OnboardingRequestDetailSerializer(obj, context=self.get_serializer_context()).data)

    # -- complete a review -------------------------------------------------
    @action(detail=True, methods=["post"], url_path=r"reviews/(?P<review_id>[^/.]+)/complete")
    def complete_review(self, request, pk=None, review_id=None):
        obj = self.get_object()
        try:
            review = obj.reviews.get(pk=review_id)
        except Review.DoesNotExist:
            raise ValidationError({"detail": "Review not found for this request."})

        # Only the matching reviewer role may complete it.
        checker = CanCompleteReview()
        if not checker.has_object_permission(request, self, review):
            raise PermissionDenied("Your role cannot complete this review type.")

        outcome = request.data.get("outcome", ReviewOutcome.PASS)
        if outcome not in ReviewOutcome.values:
            raise ValidationError({"outcome": f"Must be one of {ReviewOutcome.values}."})

        review.status = ReviewStatus.COMPLETE
        review.outcome = outcome
        review.notes = request.data.get("notes", review.notes)
        review.assigned_to = request.user
        review.completed_at = timezone.now()
        review.save()

        ActivityEvent.objects.create(
            request=obj, actor=request.user, event_type="review_completed",
            description=f"{review.get_review_type_display()} review completed ({outcome}).",
        )
        risk.apply_risk(obj)
        return Response(ReviewSerializer(review).data)

    # -- approval decision -------------------------------------------------
    @action(detail=True, methods=["post"])
    def decision(self, request, pk=None):
        obj = self.get_object()
        if not CanDecide().has_permission(request, self):
            raise PermissionDenied("Only an Approver can record a decision.")

        decision = request.data.get("decision")
        reason = (request.data.get("reason") or "").strip()
        if decision not in Decision.values:
            raise ValidationError({"decision": f"Must be one of {Decision.values}."})
        if not reason:
            raise ValidationError({"reason": "A reason is required for every decision."})

        # Map the decision onto a workflow transition (guards enforced there).
        target = {
            Decision.APPROVE: Stage.COMPLETED,
            Decision.REJECT: Stage.REJECTED,
            Decision.REQUEST_INFO: Stage.INFORMATION_COLLECTION,
        }[decision]
        try:
            workflow.transition(obj, target, actor=request.user,
                                note=f"Decision: {decision}. {reason}")
        except workflow.InvalidTransition as exc:
            raise ValidationError({"detail": str(exc)})

        record = obj.decisions.create(decision=decision, reason=reason, decided_by=request.user)
        return Response(ApprovalDecisionSerializer(record).data, status=status.HTTP_201_CREATED)

    # -- background: company verification ---------------------------------
    @action(detail=True, methods=["post"])
    def verify(self, request, pk=None):
        obj = self.get_object()
        run_company_verification.delay(obj.pk)  # eager by default; real worker if configured
        obj.refresh_from_db()
        risk.apply_risk(obj)
        return Response({"detail": "Verification queued.",
                         "verification_status": obj.supplier.verification_status})

    # -- background: AI review --------------------------------------------
    @action(detail=True, methods=["post"], url_path="ai-review")
    def ai_review(self, request, pk=None):
        obj = self.get_object()
        generate_ai_review.delay(obj.pk)
        obj.refresh_from_db()
        summary = getattr(obj, "ai_summary", None)
        from .serializers import AIReviewSummarySerializer
        return Response({
            "detail": "AI review queued.",
            "ai_summary": AIReviewSummarySerializer(summary).data if summary else None,
        })

    # -- risk (with reasons) ----------------------------------------------
    @action(detail=True, methods=["get", "post"])
    def risk(self, request, pk=None):
        obj = self.get_object()
        level, reasons = risk.apply_risk(obj)
        return Response({"risk_level": level, "reasons": reasons})

    # -- activity trail ----------------------------------------------------
    @action(detail=True, methods=["get"])
    def activity(self, request, pk=None):
        obj = self.get_object()
        return Response(ActivityEventSerializer(obj.activity.all(), many=True).data)
