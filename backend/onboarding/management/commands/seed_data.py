"""
Seed the database with demo users and a handful of onboarding cases spread across
the workflow, so the API and admin are populated on first run.

Usage:  python manage.py seed_data
Idempotent-ish: pass --fresh to wipe onboarding data first.
"""
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.utils import timezone

from onboarding import workflow
from onboarding.models import (
    DocumentStatus, DocumentType, OnboardingRequest, Review, ReviewOutcome,
    ReviewStatus, ReviewType, Role, Stage, Supplier, SupplierType, User,
)
from onboarding.services import risk
from onboarding.tasks import generate_ai_review, run_company_verification
from onboarding.views import DEFAULT_DOCUMENTS

DEMO_PASSWORD = "vendorflow"

DEMO_USERS = [
    ("rita.requester", "Rita", "Reyes", Role.REQUESTER, "Marketing"),
    ("owen.ops", "Owen", "Osei", Role.OPERATIONS, "Operations"),
    ("fiona.finance", "Fiona", "Fitz", Role.FINANCE, "Finance"),
    ("colin.compliance", "Colin", "Cole", Role.COMPLIANCE, "Compliance"),
    ("anya.approver", "Anya", "Ahmed", Role.APPROVER, "Procurement"),
]


class Command(BaseCommand):
    help = "Seed demo users and onboarding cases."

    def add_arguments(self, parser):
        parser.add_argument("--fresh", action="store_true", help="Delete existing onboarding data first.")

    def handle(self, *args, **opts):
        if opts["fresh"]:
            Supplier.objects.all().delete()
            OnboardingRequest.objects.all().delete()
            self.stdout.write(self.style.WARNING("Cleared existing suppliers and requests."))

        users = {}
        for username, first, last, role, dept in DEMO_USERS:
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"first_name": first, "last_name": last, "role": role, "department": dept,
                          "email": f"{username}@example.com"},
            )
            if created:
                user.set_password(DEMO_PASSWORD)
                user.save()
            users[role] = user

        # admin superuser for the Django admin
        if not User.objects.filter(username="admin").exists():
            admin = User.objects.create_superuser("admin", "admin@example.com", DEMO_PASSWORD)
            admin.role = Role.ADMIN
            admin.save()

        requester = users[Role.REQUESTER]

        self._make_case(
            requester, "Northwind Logistics Ltd", SupplierType.SERVICES, "SC-449182",
            "Operations", "Regional courier partner for the North depot.", Decimal("42000"),
            docs_received="all", reviews_done=[], verify=True, ai=False,
            target_stage=Stage.INFORMATION_COLLECTION, users=users,
        )
        self._make_case(
            requester, "Brightloom Software Inc", SupplierType.SOFTWARE, "SC-771020",
            "Engineering", "Annual licence for the analytics platform.", Decimal("128000"),
            docs_received="all", reviews_done=[ReviewType.OPERATIONS, ReviewType.FINANCE],
            verify=True, ai=True, target_stage=Stage.REVIEW, users=users,
        )
        self._make_case(
            requester, "Cedar & Vine Consulting", SupplierType.CONSULTING, "SC-330561",
            "Strategy", "Market-entry advisory engagement.", Decimal("265000"),
            docs_received="all", reviews_done=[ReviewType.OPERATIONS, ReviewType.FINANCE, ReviewType.COMPLIANCE],
            verify=True, ai=True, target_stage=Stage.APPROVAL, users=users,
        )
        self._make_case(
            requester, "Harbour Supplies Co", SupplierType.GOODS, "SC-118834",
            "Facilities", "Office consumables and pantry supplies.", Decimal("9000"),
            docs_received="partial", reviews_done=[], verify=False, ai=False,
            target_stage=Stage.REQUESTED, users=users,
        )

        self.stdout.write(self.style.SUCCESS("Seed complete."))
        self.stdout.write(f"Users (password '{DEMO_PASSWORD}'): "
                          + ", ".join(u[0] for u in DEMO_USERS) + ", admin")

    def _make_case(self, requester, name, stype, reg, dept, reason, spend,
                   docs_received, reviews_done, verify, ai, target_stage, users):
        supplier = Supplier.objects.create(
            legal_name=name, supplier_type=stype, registration_number=reg,
            primary_contact_name="A. Contact", primary_contact_email="contact@example.com",
        )
        req = OnboardingRequest.objects.create(
            supplier=supplier, requesting_department=dept, business_reason=reason,
            estimated_annual_spend=spend, created_by=requester,
        )
        req.activity.create(actor=requester, event_type="created",
                            description=f"Onboarding request created for {name}.")

        for doc_type, mandatory in DEFAULT_DOCUMENTS:
            status = DocumentStatus.RECEIVED
            if docs_received == "partial" and doc_type in (DocumentType.INSURANCE, DocumentType.BANK_DETAILS):
                status = DocumentStatus.MISSING
            req.documents.create(document_type=doc_type, is_mandatory=mandatory, status=status)

        for review_type in ReviewType.values:
            done = review_type in reviews_done
            req.reviews.create(
                review_type=review_type,
                status=ReviewStatus.COMPLETE if done else ReviewStatus.PENDING,
                outcome=ReviewOutcome.PASS if done else ReviewOutcome.NOT_SET,
                assigned_to=users.get(review_type) if done else None,
                completed_at=timezone.now() if done else None,
            )

        if verify:
            run_company_verification.delay(req.pk)
        if ai:
            generate_ai_review.delay(req.pk)

        # Walk the workflow forward to the intended stage (guards will hold).
        path = {
            Stage.REQUESTED: [],
            Stage.INFORMATION_COLLECTION: [Stage.INFORMATION_COLLECTION],
            Stage.REVIEW: [Stage.INFORMATION_COLLECTION, Stage.REVIEW],
            Stage.APPROVAL: [Stage.INFORMATION_COLLECTION, Stage.REVIEW, Stage.APPROVAL],
        }[target_stage]
        for stage in path:
            try:
                workflow.transition(req, stage, actor=requester)
            except workflow.InvalidTransition as exc:
                self.stdout.write(self.style.WARNING(f"  {req.reference}: {exc}"))
                break

        req.refresh_from_db()
        if ai:  # regenerate after stage set so summary reflects final state
            generate_ai_review.delay(req.pk)
        risk.apply_risk(req)
        self.stdout.write(f"  {req.reference}  {name}  → {req.get_stage_display()} "
                          f"(risk: {req.get_risk_level_display()})")
