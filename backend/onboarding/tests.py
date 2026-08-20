"""
Focused tests for the rules that matter most: workflow guards, role permissions,
and the service integrations. Run with:  python manage.py test
"""
from decimal import Decimal

from django.test import TestCase
from rest_framework.test import APIClient

from . import workflow
from .models import (
    DocumentStatus, OnboardingRequest, Review, ReviewOutcome, ReviewStatus,
    ReviewType, Role, Stage, Supplier, SupplierType, User,
)
from .services import risk, verification
from .views import DEFAULT_DOCUMENTS


def make_case(spend="50000"):
    requester = User.objects.create_user("req", role=Role.REQUESTER)
    supplier = Supplier.objects.create(legal_name="Acme Ltd", supplier_type=SupplierType.SERVICES,
                                       registration_number="SC-123456")
    req = OnboardingRequest.objects.create(supplier=supplier, requesting_department="IT",
                                           business_reason="x", estimated_annual_spend=Decimal(spend),
                                           created_by=requester)
    for dt, mand in DEFAULT_DOCUMENTS:
        req.documents.create(document_type=dt, is_mandatory=mand, status=DocumentStatus.RECEIVED)
    for rt in ReviewType.values:
        req.reviews.create(review_type=rt)
    return req, requester


class WorkflowGuardTests(TestCase):
    def test_cannot_approve_with_incomplete_reviews(self):
        req, requester = make_case()
        workflow.transition(req, Stage.INFORMATION_COLLECTION, requester)
        workflow.transition(req, Stage.REVIEW, requester)
        with self.assertRaises(workflow.InvalidTransition):
            workflow.transition(req, Stage.APPROVAL, requester)

    def test_illegal_jump_is_rejected(self):
        req, requester = make_case()
        with self.assertRaises(workflow.InvalidTransition):
            workflow.transition(req, Stage.COMPLETED, requester)

    def test_cannot_enter_review_with_missing_mandatory_docs(self):
        req, requester = make_case()
        req.documents.filter(is_mandatory=True).update(status=DocumentStatus.MISSING)
        workflow.transition(req, Stage.INFORMATION_COLLECTION, requester)
        with self.assertRaises(workflow.InvalidTransition):
            workflow.transition(req, Stage.REVIEW, requester)

    def test_full_happy_path(self):
        req, requester = make_case()
        workflow.transition(req, Stage.INFORMATION_COLLECTION, requester)
        workflow.transition(req, Stage.REVIEW, requester)
        req.reviews.update(status=ReviewStatus.COMPLETE, outcome=ReviewOutcome.PASS)
        workflow.transition(req, Stage.APPROVAL, requester)
        workflow.transition(req, Stage.COMPLETED, requester)
        self.assertTrue(req.is_terminal)


class PermissionTests(TestCase):
    def setUp(self):
        self.req, self.requester = make_case()
        self.finance = User.objects.create_user("fin", role=Role.FINANCE)
        self.compliance = User.objects.create_user("comp", role=Role.COMPLIANCE)
        self.approver = User.objects.create_user("app", role=Role.APPROVER)
        workflow.transition(self.req, Stage.INFORMATION_COLLECTION, self.requester)
        workflow.transition(self.req, Stage.REVIEW, self.requester)

    def test_reviewer_cannot_complete_other_review_type(self):
        c = APIClient(); c.force_authenticate(self.finance)
        comp_review = Review.objects.get(request=self.req, review_type=ReviewType.COMPLIANCE)
        r = c.post(f"/api/requests/{self.req.id}/reviews/{comp_review.id}/complete/",
                   {"outcome": "pass"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_non_approver_cannot_decide(self):
        c = APIClient(); c.force_authenticate(self.finance)
        r = c.post(f"/api/requests/{self.req.id}/decision/",
                   {"decision": "approve", "reason": "n/a"}, format="json")
        self.assertEqual(r.status_code, 403)


class ServiceTests(TestCase):
    def test_verification_is_deterministic(self):
        a = verification.lookup_company("SC-123456", "Acme Ltd")
        b = verification.lookup_company("SC-123456", "Acme Ltd")
        self.assertEqual(a, b)

    def test_high_spend_missing_docs_is_high_risk(self):
        req, _ = make_case(spend="300000")
        req.documents.filter(is_mandatory=True).update(status=DocumentStatus.MISSING)
        level, reasons = risk.score_request(req)
        self.assertEqual(level, "high")
        self.assertTrue(reasons)
