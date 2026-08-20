"""
Mock AI review service.

Generates a short, human-readable summary an approver can skim before making a
decision, plus a list of structured flags (missing info, inconsistencies). It is
intentionally rule-driven rather than a real model call so it runs offline and
deterministically — but it is written as a single `generate_summary(facts)`
function taking a plain dict, so the internals could be replaced with a real LLM
prompt without changing any caller.

Design note: this stays OUT of the workflow. The AI output is advisory only —
nothing here changes a stage or an outcome. It supports the human decision; it
does not make it.
"""
from dataclasses import dataclass, field


@dataclass
class AIReview:
    summary: str
    flags: list = field(default_factory=list)
    model_name: str = "mock-reviewer-v1"


def _flag(level, message):
    return {"level": level, "message": message}


def build_facts(request) -> dict:
    """Collect the facts the reviewer would otherwise gather by hand."""
    docs = list(request.documents.all())
    reviews = list(request.reviews.all())
    supplier = request.supplier
    return {
        "reference": request.reference,
        "supplier_name": supplier.legal_name,
        "supplier_type": supplier.get_supplier_type_display(),
        "spend": float(request.estimated_annual_spend),
        "verification_status": supplier.verification_status,
        "company_status": supplier.company_status,
        "documents": [
            {"type": d.get_document_type_display(), "status": d.status, "mandatory": d.is_mandatory}
            for d in docs
        ],
        "reviews": [
            {"type": r.get_review_type_display(), "status": r.status, "outcome": r.outcome}
            for r in reviews
        ],
    }


def generate_summary(facts: dict) -> AIReview:
    """Produce an advisory summary + flags from a facts dict."""
    lines = []
    flags = []

    received = [d for d in facts["documents"] if d["status"] in ("received", "verified")]
    missing_mandatory = [
        d for d in facts["documents"] if d["mandatory"] and d["status"] == "missing"
    ]
    lines.append(
        f"{facts['supplier_name']} ({facts['supplier_type']}) requested at an estimated "
        f"£{facts['spend']:,.0f} annual spend."
    )
    lines.append(
        f"Documentation: {len(received)} of {len(facts['documents'])} items received."
    )
    if missing_mandatory:
        names = ", ".join(d["type"] for d in missing_mandatory)
        lines.append(f"Outstanding mandatory items: {names}.")
        flags.append(_flag("warning", f"Missing mandatory documents: {names}."))

    complete = [r for r in facts["reviews"] if r["status"] == "complete"]
    lines.append(f"Reviews: {len(complete)} of {len(facts['reviews'])} complete.")
    for r in facts["reviews"]:
        if r["status"] == "complete" and r["outcome"] in ("concerns", "fail"):
            label = "concerns" if r["outcome"] == "concerns" else "a failure"
            flags.append(_flag("critical" if r["outcome"] == "fail" else "warning",
                               f"{r['type']} review recorded {label}."))

    # Verification / status consistency
    if facts["verification_status"] == "verified" and facts["company_status"] not in ("active", ""):
        flags.append(_flag("warning",
                            f"Registry shows company status '{facts['company_status']}', not active."))
    if facts["verification_status"] in ("mismatch",):
        flags.append(_flag("critical", "Supplier name does not match the company registry."))
    if facts["verification_status"] == "not_checked":
        flags.append(_flag("info", "Company verification has not been run yet."))

    # Spend-based nudge
    if facts["spend"] >= 100000 and not any(f["level"] == "critical" for f in flags):
        lines.append("High estimated spend — confirm budget sign-off before approval.")

    if not flags:
        lines.append("No inconsistencies detected. Case appears ready for a decision.")

    return AIReview(summary=" ".join(lines), flags=flags)


def review_request(request) -> AIReview:
    return generate_summary(build_facts(request))
