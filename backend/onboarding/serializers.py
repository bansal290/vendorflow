from rest_framework import serializers

from .models import (
    ActivityEvent,
    AIReviewSummary,
    ApprovalDecision,
    OnboardingRequest,
    Review,
    Supplier,
    SupplierDocument,
    VerificationResult,
)


class SupplierDocumentSerializer(serializers.ModelSerializer):
    document_type_display = serializers.CharField(source="get_document_type_display", read_only=True)

    class Meta:
        model = SupplierDocument
        fields = ["id", "document_type", "document_type_display", "status", "is_mandatory", "note", "updated_at"]


class ReviewSerializer(serializers.ModelSerializer):
    review_type_display = serializers.CharField(source="get_review_type_display", read_only=True)
    assigned_to_name = serializers.CharField(source="assigned_to.get_full_name", read_only=True, default="")

    class Meta:
        model = Review
        fields = [
            "id", "review_type", "review_type_display", "assigned_to", "assigned_to_name",
            "status", "outcome", "notes", "completed_at",
        ]
        read_only_fields = ["completed_at"]


class ActivityEventSerializer(serializers.ModelSerializer):
    actor_name = serializers.CharField(source="actor.get_full_name", read_only=True, default="System")

    class Meta:
        model = ActivityEvent
        fields = ["id", "event_type", "description", "actor_name", "created_at"]


class ApprovalDecisionSerializer(serializers.ModelSerializer):
    decided_by_name = serializers.CharField(source="decided_by.get_full_name", read_only=True, default="")
    decision_display = serializers.CharField(source="get_decision_display", read_only=True)

    class Meta:
        model = ApprovalDecision
        fields = ["id", "decision", "decision_display", "reason", "decided_by_name", "created_at"]


class VerificationResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = VerificationResult
        fields = [
            "registered_name", "registration_number", "company_status",
            "registered_country", "name_matches_request", "checked_at",
        ]


class SupplierSerializer(serializers.ModelSerializer):
    verification = VerificationResultSerializer(read_only=True)
    supplier_type_display = serializers.CharField(source="get_supplier_type_display", read_only=True)
    verification_status_display = serializers.CharField(source="get_verification_status_display", read_only=True)

    class Meta:
        model = Supplier
        fields = [
            "id", "legal_name", "trading_name", "supplier_type", "supplier_type_display",
            "registration_number", "registered_country", "company_status",
            "verification_status", "verification_status_display",
            "primary_contact_name", "primary_contact_email", "verification",
        ]


class AIReviewSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = AIReviewSummary
        fields = ["summary", "flags", "model_name", "generated_at"]


class OnboardingRequestListSerializer(serializers.ModelSerializer):
    supplier_name = serializers.CharField(source="supplier.legal_name", read_only=True)
    stage_display = serializers.CharField(source="get_stage_display", read_only=True)
    risk_display = serializers.CharField(source="get_risk_level_display", read_only=True)
    created_by_name = serializers.CharField(source="created_by.get_full_name", read_only=True, default="")

    class Meta:
        model = OnboardingRequest
        fields = [
            "id", "reference", "supplier_name", "requesting_department",
            "estimated_annual_spend", "stage", "stage_display",
            "risk_level", "risk_display", "created_by_name", "created_at", "updated_at",
        ]


class OnboardingRequestDetailSerializer(OnboardingRequestListSerializer):
    supplier = SupplierSerializer(read_only=True)
    documents = SupplierDocumentSerializer(many=True, read_only=True)
    reviews = ReviewSerializer(many=True, read_only=True)
    activity = ActivityEventSerializer(many=True, read_only=True)
    decisions = ApprovalDecisionSerializer(many=True, read_only=True)
    ai_summary = AIReviewSummarySerializer(read_only=True)

    class Meta(OnboardingRequestListSerializer.Meta):
        fields = OnboardingRequestListSerializer.Meta.fields + [
            "business_reason", "supplier", "documents", "reviews",
            "activity", "decisions", "ai_summary",
        ]


class CreateOnboardingRequestSerializer(serializers.Serializer):
    """Create a supplier + onboarding request together in one call, and seed the
    standard document checklist and the three reviews."""

    legal_name = serializers.CharField(max_length=200)
    supplier_type = serializers.ChoiceField(choices=Supplier._meta.get_field("supplier_type").choices)
    registration_number = serializers.CharField(max_length=64, required=False, allow_blank=True)
    requesting_department = serializers.CharField(max_length=120)
    business_reason = serializers.CharField()
    estimated_annual_spend = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    primary_contact_name = serializers.CharField(max_length=120, required=False, allow_blank=True)
    primary_contact_email = serializers.EmailField(required=False, allow_blank=True)
