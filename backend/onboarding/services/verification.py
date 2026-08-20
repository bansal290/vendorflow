"""
Mock external company-registry lookup.

Simulates calling a registry (e.g. Companies House) by registration number and
returning the registered name, number, status and country. It is deterministic:
the same registration number always yields the same result, which makes demos and
tests reproducible. No network call and no API key are required.

This module knows nothing about Django models — it takes primitives and returns a
plain dataclass, so it can be swapped for a real HTTP client behind the same
interface without touching the views or workflow.
"""
from dataclasses import dataclass
from hashlib import sha256


@dataclass
class RegistryRecord:
    found: bool
    registered_name: str
    registration_number: str
    company_status: str
    registered_country: str


_STATUSES = ["active", "active", "active", "dormant", "dissolved"]
_COUNTRIES = ["United Kingdom", "Ireland", "United States", "Germany", "Netherlands"]


def lookup_company(registration_number: str, expected_name: str = "") -> RegistryRecord:
    """Return a (mock) registry record for a registration number."""
    number = (registration_number or "").strip()
    if not number:
        return RegistryRecord(False, "", "", "", "")

    digest = sha256(number.encode()).hexdigest()
    seed = int(digest[:8], 16)

    # ~1 in 12 numbers are treated as "not found" to exercise that branch.
    if seed % 12 == 0:
        return RegistryRecord(False, "", number, "not_found", "")

    status = _STATUSES[seed % len(_STATUSES)]
    country = _COUNTRIES[(seed // 7) % len(_COUNTRIES)]
    # The registry's canonical name usually matches, but occasionally differs to
    # exercise the mismatch path used by the risk rules.
    registered_name = expected_name or f"Company {number}"
    if seed % 9 == 0 and expected_name:
        registered_name = f"{expected_name} Holdings Ltd"

    return RegistryRecord(
        found=True,
        registered_name=registered_name,
        registration_number=number,
        company_status=status,
        registered_country=country,
    )
