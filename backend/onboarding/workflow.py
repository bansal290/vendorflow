"""
Workflow logic for an onboarding request.

The happy path is:

    Requested → Information Collection → Review → Approval → Completed

with two side exits available from the Approval gate: a rejection (terminal) and
a "request more information" bounce back to Information Collection.

Rather than let any code set `stage` directly, transitions go through
`transition()` which:
  1. rejects moves that are not in the allowed graph, and
  2. enforces gate guards (e.g. you cannot enter Approval while mandatory
     reviews are incomplete, and you cannot leave Information Collection while
     mandatory documents are missing).

Keeping this in one module means the rules are testable and there is a single
place to reason about "can this case move forward?".
"""
from django.utils import timezone

from .models import (
    ActivityEvent,
    DocumentStatus,
    ReviewStatus,
    Stage,
)


class InvalidTransition(Exception):
    """Raised when a requested stage change is not allowed."""


# Allowed forward/side transitions. Terminal stages have no outgoing edges.
ALLOWED = {
    Stage.REQUESTED: {Stage.INFORMATION_COLLECTION, Stage.REJECTED},
    Stage.INFORMATION_COLLECTION: {Stage.REVIEW, Stage.REJECTED},
    Stage.REVIEW: {Stage.APPROVAL, Stage.INFORMATION_COLLECTION, Stage.REJECTED},
    Stage.APPROVAL: {Stage.COMPLETED, Stage.REJECTED, Stage.INFORMATION_COLLECTION},
    Stage.COMPLETED: set(),
    Stage.REJECTED: set(),
}


def mandatory_documents_outstanding(request):
    return list(
        request.documents.filter(is_mandatory=True).exclude(status=DocumentStatus.RECEIVED).exclude(
            status=DocumentStatus.VERIFIED
        )
    )


def incomplete_reviews(request):
    return list(request.reviews.exclude(status=ReviewStatus.COMPLETE))


def _guard(request, target):
    """Raise InvalidTransition if a gate condition for `target` is not met."""
    if target == Stage.REVIEW:
        missing = mandatory_documents_outstanding(request)
        if missing:
            names = ", ".join(d.get_document_type_display() for d in missing)
            raise InvalidTransition(f"Cannot start Review — mandatory documents outstanding: {names}.")

    if target == Stage.APPROVAL:
        pending = incomplete_reviews(request)
        if pending:
            names = ", ".join(r.get_review_type_display() for r in pending)
            raise InvalidTransition(f"Cannot move to Approval — reviews incomplete: {names}.")

    if target == Stage.COMPLETED:
        # A supplier must never be approved while mandatory reviews remain
        # incomplete. This is the core invariant called out in the brief.
        pending = incomplete_reviews(request)
        if pending:
            names = ", ".join(r.get_review_type_display() for r in pending)
            raise InvalidTransition(f"Cannot approve — reviews incomplete: {names}.")


def can_transition(request, target):
    return target in ALLOWED.get(request.stage, set())


def transition(request, target, actor=None, note=""):
    """Move `request` to `target`, enforcing the graph and gate guards.

    Records an ActivityEvent and returns the saved request. Raises
    InvalidTransition on any illegal move.
    """
    if request.stage == target:
        raise InvalidTransition(f"Request is already in stage '{request.get_stage_display()}'.")
    if not can_transition(request, target):
        raise InvalidTransition(
            f"Illegal transition {request.stage} → {target}."
        )
    _guard(request, target)

    previous = request.stage
    request.stage = target
    request.save(update_fields=["stage", "updated_at"])

    ActivityEvent.objects.create(
        request=request,
        actor=actor,
        event_type="stage_changed",
        description=(note or f"Stage moved from {previous} to {target}."),
    )
    return request
