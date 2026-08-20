"""
Domain model for VendorFlow.

Concepts and how they relate:

    User ──requests──▶ OnboardingRequest ──about──▶ Supplier
                             │
             ┌───────────────┼────────────────────────────┐
             ▼               ▼                ▼            ▼
        Document (n)     Review (n)     ApprovalDecision  ActivityEvent (n)
                                          (0..1 active)
        Supplier ──has──▶ VerificationResult (0..1)
        OnboardingRequest ──has──▶ AIReviewSummary (0..1, regenerated)

The OnboardingRequest is the "case" that moves through the workflow. The Supplier
is the company entity whose identity can be verified against an external registry.
Splitting them keeps registry-verifiable facts (legal name, registration number,
status) separate from process facts (who requested it, spend, current stage).
"""
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


# ---------------------------------------------------------------------------
# Users & roles
# ---------------------------------------------------------------------------
class Role(models.TextChoices):
    REQUESTER = "requester", "Requester"
    OPERATIONS = "operations", "Operations Reviewer"
    FINANCE = "finance", "Finance Reviewer"
    COMPLIANCE = "compliance", "Compliance Reviewer"
    APPROVER = "approver", "Approver"
    ADMIN = "admin", "Administrator"


class User(AbstractUser):
    """A single primary role per user.

    Simplification: real deployments often let one person hold several reviewer
    hats. A single-role model keeps permission checks unambiguous for the MVP and
    maps cleanly onto the three review types plus the approval gate. Multi-role
    support would become a ManyToMany to Role without changing the permission API.
    """

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.REQUESTER)
    department = models.CharField(max_length=120, blank=True)

    def is_reviewer_for(self, review_type: str) -> bool:
        return self.role == review_type  # review_type values mirror Role values

    def __str__(self):
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"


# ---------------------------------------------------------------------------
# Supplier & verification
# ---------------------------------------------------------------------------
class SupplierType(models.TextChoices):
    GOODS = "goods", "Goods"
    SERVICES = "services", "Services"
    SOFTWARE = "software", "Software / SaaS"
    CONSULTING = "consulting", "Consulting"
    OTHER = "other", "Other"


class VerificationStatus(models.TextChoices):
    NOT_CHECKED = "not_checked", "Not checked"
    PENDING = "pending", "Verification pending"
    VERIFIED = "verified", "Verified"
    MISMATCH = "mismatch", "Mismatch"
    NOT_FOUND = "not_found", "Not found"


class Supplier(models.Model):
    legal_name = models.CharField(max_length=200)
    trading_name = models.CharField(max_length=200, blank=True)
    supplier_type = models.CharField(max_length=20, choices=SupplierType.choices)
    registration_number = models.CharField(max_length=64, blank=True)
    registered_country = models.CharField(max_length=64, blank=True)
    company_status = models.CharField(max_length=64, blank=True)  # from registry
    verification_status = models.CharField(
        max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.NOT_CHECKED
    )
    primary_contact_name = models.CharField(max_length=120, blank=True)
    primary_contact_email = models.EmailField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.legal_name


class VerificationResult(models.Model):
    """Snapshot returned by the (mocked) external company registry lookup."""

    supplier = models.OneToOneField(Supplier, on_delete=models.CASCADE, related_name="verification")
    registered_name = models.CharField(max_length=200)
    registration_number = models.CharField(max_length=64)
    company_status = models.CharField(max_length=64)
    registered_country = models.CharField(max_length=64)
    name_matches_request = models.BooleanField(default=False)
    checked_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Verification of {self.registered_name}"


# ---------------------------------------------------------------------------
# Onboarding request (the case) & workflow
# ---------------------------------------------------------------------------
class Stage(models.TextChoices):
    REQUESTED = "requested", "Requested"
    INFORMATION_COLLECTION = "information_collection", "Information Collection"
    REVIEW = "review", "Review"
    APPROVAL = "approval", "Approval"
    COMPLETED = "completed", "Completed"
    REJECTED = "rejected", "Rejected"


class RiskLevel(models.TextChoices):
    LOW = "low", "Low"
    MEDIUM = "medium", "Medium"
    HIGH = "high", "High"
    UNKNOWN = "unknown", "Unknown"


class OnboardingRequest(models.Model):
    reference = models.CharField(max_length=20, unique=True, editable=False)
    supplier = models.ForeignKey(Supplier, on_delete=models.CASCADE, related_name="requests")

    requesting_department = models.CharField(max_length=120)
    business_reason = models.TextField()
    estimated_annual_spend = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    stage = models.CharField(max_length=30, choices=Stage.choices, default=Stage.REQUESTED)
    risk_level = models.CharField(max_length=10, choices=RiskLevel.choices, default=RiskLevel.UNKNOWN)

    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_requests"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        if not self.reference:
            self.reference = self._generate_reference()
        super().save(*args, **kwargs)

    @staticmethod
    def _generate_reference():
        from datetime import date

        year = date.today().year
        last = OnboardingRequest.objects.filter(reference__startswith=f"VF-{year}-").count()
        return f"VF-{year}-{last + 1:04d}"

    @property
    def is_terminal(self):
        return self.stage in {Stage.COMPLETED, Stage.REJECTED}

    def __str__(self):
        return f"{self.reference} — {self.supplier.legal_name}"


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------
class DocumentType(models.TextChoices):
    REGISTRATION = "registration", "Company registration"
    INSURANCE = "insurance", "Insurance certificate"
    BANK_DETAILS = "bank_details", "Bank details"
    TAX_INFO = "tax_info", "Tax information"
    COMPLIANCE_QUESTIONNAIRE = "compliance_questionnaire", "Compliance questionnaire"


class DocumentStatus(models.TextChoices):
    MISSING = "missing", "Missing"
    RECEIVED = "received", "Received"
    VERIFIED = "verified", "Verified"


class SupplierDocument(models.Model):
    """Document metadata only — no real file storage is required for the MVP."""

    request = models.ForeignKey(OnboardingRequest, on_delete=models.CASCADE, related_name="documents")
    document_type = models.CharField(max_length=30, choices=DocumentType.choices)
    status = models.CharField(max_length=10, choices=DocumentStatus.choices, default=DocumentStatus.MISSING)
    is_mandatory = models.BooleanField(default=True)
    note = models.CharField(max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ("request", "document_type")

    def __str__(self):
        return f"{self.get_document_type_display()} [{self.status}]"


# ---------------------------------------------------------------------------
# Reviews
# ---------------------------------------------------------------------------
class ReviewType(models.TextChoices):
    OPERATIONS = "operations", "Operations"
    FINANCE = "finance", "Finance"
    COMPLIANCE = "compliance", "Compliance"


class ReviewStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    IN_PROGRESS = "in_progress", "In progress"
    COMPLETE = "complete", "Complete"


class ReviewOutcome(models.TextChoices):
    NOT_SET = "not_set", "Not set"
    PASS = "pass", "Pass"
    CONCERNS = "concerns", "Pass with concerns"
    FAIL = "fail", "Fail"


class Review(models.Model):
    request = models.ForeignKey(OnboardingRequest, on_delete=models.CASCADE, related_name="reviews")
    review_type = models.CharField(max_length=20, choices=ReviewType.choices)
    assigned_to = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="reviews"
    )
    status = models.CharField(max_length=15, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)
    outcome = models.CharField(max_length=15, choices=ReviewOutcome.choices, default=ReviewOutcome.NOT_SET)
    notes = models.TextField(blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ("request", "review_type")

    @property
    def is_complete(self):
        return self.status == ReviewStatus.COMPLETE

    def __str__(self):
        return f"{self.get_review_type_display()} review of {self.request.reference}"


# ---------------------------------------------------------------------------
# Approval decision
# ---------------------------------------------------------------------------
class Decision(models.TextChoices):
    APPROVE = "approve", "Approve"
    REJECT = "reject", "Reject"
    REQUEST_INFO = "request_info", "Request more information"


class ApprovalDecision(models.Model):
    request = models.ForeignKey(OnboardingRequest, on_delete=models.CASCADE, related_name="decisions")
    decision = models.CharField(max_length=15, choices=Decision.choices)
    reason = models.TextField()
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="decisions")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_decision_display()} on {self.request.reference}"


# ---------------------------------------------------------------------------
# Activity history (append-only audit log)
# ---------------------------------------------------------------------------
class ActivityEvent(models.Model):
    request = models.ForeignKey(OnboardingRequest, on_delete=models.CASCADE, related_name="activity")
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="activity"
    )
    event_type = models.CharField(max_length=50)
    description = models.CharField(max_length=500)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"[{self.request.reference}] {self.event_type}"


# ---------------------------------------------------------------------------
# AI review summary (output stored separately from business logic)
# ---------------------------------------------------------------------------
class AIReviewSummary(models.Model):
    request = models.OneToOneField(OnboardingRequest, on_delete=models.CASCADE, related_name="ai_summary")
    summary = models.TextField()
    flags = models.JSONField(default=list)  # list of {"level": "...", "message": "..."}
    model_name = models.CharField(max_length=80, default="mock-reviewer-v1")
    generated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"AI summary for {self.request.reference}"
