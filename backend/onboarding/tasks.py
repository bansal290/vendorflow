"""
Background processing.

Company verification and AI review generation are the two longer-running jobs in
the system (a real registry call and a real model call would both be slow and
rate-limited). They are implemented as Celery tasks so they can run on a worker
off the request/response path.

For the assessment, CELERY_TASK_ALWAYS_EAGER defaults to True, so calling
`.delay()` executes inline and the project runs with a single `runserver` — no
broker required. Flip that env var and point CELERY_BROKER_URL at Redis to run a
real worker (`celery -A config worker -l info`) with no code changes.
"""
from celery import shared_task
from django.utils import timezone

from .models import (
    ActivityEvent,
    AIReviewSummary,
    OnboardingRequest,
    VerificationResult,
    VerificationStatus,
)
from .services import ai_review, verification


@shared_task
def run_company_verification(request_id: int):
    request = OnboardingRequest.objects.select_related("supplier").get(pk=request_id)
    supplier = request.supplier

    record = verification.lookup_company(supplier.registration_number, supplier.legal_name)

    if not record.found:
        supplier.verification_status = VerificationStatus.NOT_FOUND
        supplier.save(update_fields=["verification_status"])
        ActivityEvent.objects.create(
            request=request, event_type="verification",
            description="Company verification returned no match.",
        )
        return {"status": "not_found"}

    name_matches = record.registered_name.lower().startswith(supplier.legal_name.lower())
    supplier.company_status = record.company_status
    supplier.registered_country = record.registered_country
    supplier.verification_status = (
        VerificationStatus.VERIFIED if name_matches else VerificationStatus.MISMATCH
    )
    supplier.save(update_fields=["company_status", "registered_country", "verification_status"])

    VerificationResult.objects.update_or_create(
        supplier=supplier,
        defaults={
            "registered_name": record.registered_name,
            "registration_number": record.registration_number,
            "company_status": record.company_status,
            "registered_country": record.registered_country,
            "name_matches_request": name_matches,
        },
    )
    ActivityEvent.objects.create(
        request=request, event_type="verification",
        description=f"Company verification: {supplier.verification_status} "
                    f"(status '{record.company_status}', {record.registered_country}).",
    )
    return {"status": supplier.verification_status}


@shared_task
def generate_ai_review(request_id: int):
    request = (
        OnboardingRequest.objects.select_related("supplier")
        .prefetch_related("documents", "reviews")
        .get(pk=request_id)
    )
    result = ai_review.review_request(request)
    AIReviewSummary.objects.update_or_create(
        request=request,
        defaults={"summary": result.summary, "flags": result.flags, "model_name": result.model_name},
    )
    ActivityEvent.objects.create(
        request=request, event_type="ai_review",
        description=f"AI review generated ({len(result.flags)} flag(s)).",
    )
    return {"flags": len(result.flags)}
