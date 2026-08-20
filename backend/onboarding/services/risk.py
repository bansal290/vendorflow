"""
Optional stretch: a simple, explainable Low / Medium / High risk indicator.

Deliberately rule-based rather than a model — every contribution is transparent
and can be shown to the user ("why is this High?"). Points accumulate from spend,
missing documentation, verification status and review outcomes, then map to a band.
"""
from .. import models as m


def score_request(request):
    """Return (risk_level, reasons) for an onboarding request."""
    points = 0
    reasons = []

    spend = float(request.estimated_annual_spend or 0)
    if spend >= 250_000:
        points += 3
        reasons.append("Very high estimated spend (≥ £250k).")
    elif spend >= 100_000:
        points += 2
        reasons.append("High estimated spend (≥ £100k).")
    elif spend >= 25_000:
        points += 1
        reasons.append("Moderate estimated spend (≥ £25k).")

    missing = request.documents.filter(
        is_mandatory=True, status=m.DocumentStatus.MISSING
    ).count()
    if missing:
        points += min(missing, 3)
        reasons.append(f"{missing} mandatory document(s) missing.")

    vs = request.supplier.verification_status
    if vs in (m.VerificationStatus.NOT_FOUND, m.VerificationStatus.MISMATCH):
        points += 3
        reasons.append("Company could not be verified / name mismatch.")
    elif vs == m.VerificationStatus.NOT_CHECKED:
        points += 1
        reasons.append("Company not yet verified.")

    if request.supplier.company_status and request.supplier.company_status not in ("active", ""):
        points += 2
        reasons.append(f"Registry status is '{request.supplier.company_status}'.")

    if request.reviews.filter(outcome=m.ReviewOutcome.FAIL).exists():
        points += 3
        reasons.append("At least one review failed.")
    if request.reviews.filter(outcome=m.ReviewOutcome.CONCERNS).exists():
        points += 1
        reasons.append("At least one review raised concerns.")

    if points >= 6:
        level = m.RiskLevel.HIGH
    elif points >= 3:
        level = m.RiskLevel.MEDIUM
    else:
        level = m.RiskLevel.LOW

    return level, reasons


def apply_risk(request):
    """Compute and persist the risk level on the request."""
    level, reasons = score_request(request)
    if request.risk_level != level:
        request.risk_level = level
        request.save(update_fields=["risk_level", "updated_at"])
    return level, reasons
