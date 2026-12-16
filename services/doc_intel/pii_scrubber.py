"""DPDP Act 2023 PII Scrubber for GovConnect.

Blocks and redacts personal identifiers (Aadhaar, PAN, personal mobile numbers,
personal emails) before any extracted text or official directory record is saved.
Preserves official government/PSU emails (.gov.in, .nic.in, .org.in).
"""

import re
from dataclasses import dataclass

# 12-digit Aadhaar (formatted 1234 5678 9012 or 1234-5678-9012 or 123456789012)
AADHAAR_RE = re.compile(r"(?<!\d)([2-9]\d{3}[\s-]?\d{4}[\s-]?\d{4})(?!\d)")

# 10-char Indian PAN (ABCDE1234F)
PAN_RE = re.compile(r"\b([A-Z]{5}\d{4}[A-Z])\b")

# Indian 10-digit personal mobile numbers (with optional +91 / 0 prefix)
MOBILE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?|0)?([6-9]\d{9})(?!\d)")

# Personal email domains to redact while keeping .gov.in / .nic.in official emails
PERSONAL_EMAIL_RE = re.compile(
    r"\b[a-zA-Z0-9._%+-]+@(?:gmail|yahoo|ymail|outlook|hotmail|live|rediffmail|icloud|protonmail)\.[a-zA-Z]{2,}\b",
    re.IGNORECASE,
)

OFFICIAL_EMAIL_DOMAINS = (".gov.in", ".nic.in", ".org.in", ".ac.in", ".res.in")


@dataclass(frozen=True)
class ScrubResult:
    cleaned_text: str
    redactions_count: int
    redacted_categories: tuple[str, ...]


def scrub_text(text: str) -> ScrubResult:
    if not text:
        return ScrubResult(cleaned_text=text, redactions_count=0, redacted_categories=())

    categories: list[str] = []
    total = 0
    cleaned = text

    for label, pattern, replacement in (
        ("AADHAAR", AADHAAR_RE, "[REDACTED_AADHAAR]"),
        ("PAN", PAN_RE, "[REDACTED_PAN]"),
        ("PERSONAL_EMAIL", PERSONAL_EMAIL_RE, "[REDACTED_PERSONAL_EMAIL]"),
        ("PERSONAL_MOBILE", MOBILE_RE, "[REDACTED_MOBILE]"),
    ):
        cleaned, count = pattern.subn(replacement, cleaned)
        if count > 0:
            total += count
            categories.append(label)

    return ScrubResult(
        cleaned_text=cleaned,
        redactions_count=total,
        redacted_categories=tuple(categories),
    )


def is_allowed_official_email(email: str | None) -> bool:
    if not email or "@" not in email:
        return False
    domain = email.strip().lower().split("@", 1)[1]
    return any(domain == suffix.lstrip(".") or domain.endswith(suffix) for suffix in OFFICIAL_EMAIL_DOMAINS)
