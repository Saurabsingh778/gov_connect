import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from services.doc_intel.schemas import (
    ExtractedOfficialRecord,
    ExtractedProject,
    ExtractedTender,
)

GOLDEN_PATH = Path(__file__).resolve().parents[1] / "golden" / "sample_golden_records.json"


def test_golden_records_validate_cleanly() -> None:
    payload = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    for row in payload["tenders"]:
        tender = ExtractedTender.model_validate(row)
        assert tender.official_ref_no
    for row in payload["projects"]:
        project = ExtractedProject.model_validate(row)
        assert project.sanctioned_budget_inr is not None
    for row in payload["officials"]:
        official = ExtractedOfficialRecord.model_validate(row)
        assert official.office_email and official.office_email.endswith(("@nic.in", ".nic.in", "@gov.in", ".gov.in"))


def test_rejects_personal_email_in_official_directory() -> None:
    payload = json.loads(GOLDEN_PATH.read_text(encoding="utf-8"))
    bad_official = dict(payload["officials"][0])
    bad_official["office_email"] = "private.person@gmail.com"
    with pytest.raises(ValidationError):
        ExtractedOfficialRecord.model_validate(bad_official)
