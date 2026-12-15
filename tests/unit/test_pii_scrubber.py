from services.doc_intel.pii_scrubber import is_allowed_official_email, scrub_text


def test_scrubs_aadhaar_pan_mobile_and_personal_email() -> None:
    raw = (
        "Contact Officer at ce.pwd@nic.in or personal.user@gmail.com. "
        "Personal mobile: +91 9876543210, Aadhaar: 2345 6789 0123, PAN: ABCDE1234F."
    )
    res = scrub_text(raw)
    assert "ce.pwd@nic.in" in res.cleaned_text
    assert "personal.user@gmail.com" not in res.cleaned_text
    assert "9876543210" not in res.cleaned_text
    assert "2345 6789 0123" not in res.cleaned_text
    assert "ABCDE1234F" not in res.cleaned_text
    assert res.redactions_count == 4
    assert set(res.redacted_categories) == {"AADHAAR", "PAN", "PERSONAL_EMAIL", "PERSONAL_MOBILE"}


def test_official_email_allowlist() -> None:
    assert is_allowed_official_email("nodal.officer@gov.in") is True
    assert is_allowed_official_email("director@nic.in") is True
    assert is_allowed_official_email("officer.private@gmail.com") is False
    assert is_allowed_official_email(None) is False
