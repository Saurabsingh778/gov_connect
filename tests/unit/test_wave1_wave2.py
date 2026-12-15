from decimal import Decimal
from unittest.mock import MagicMock

from services.connectors.wave1.igod_connector import parse_igod_organizations_html
from services.connectors.wave1.lgd_connector import parse_lgd_csv
from services.connectors.wave2.ocds_normalizer import normalize_ocds_release
from services.connectors.wave2.ogd_client import DataGovInClient


def test_parse_lgd_states_and_districts() -> None:
    states_csv = "State Code,State Name (In English)\n9,UTTAR PRADESH\n27,MAHARASHTRA\n"
    districts_csv = "District Code,District Name (In English),State Code\n119,ALIGARH,9\n"

    states = parse_lgd_csv(states_csv, level="STATE")
    districts = parse_lgd_csv(districts_csv, level="DISTRICT")

    assert len(states) == 2
    assert states[0]["lgd_code"] == "9"
    assert "UP" in states[0]["aliases_json"]
    assert len(districts) == 1
    assert districts[0]["name"] == "Aligarh"
    assert districts[0]["state_lgd_code"] == "9"


def test_parse_igod_html_and_scrubs_pii() -> None:
    sample_html = '''
    <html><body>
      <a href="/organization/morth">Ministry of Road Transport and Highways</a>
      <a href="https://railways.gov.in">Ministry of Railways (contact +91 9876543210)</a>
      <a href="/home">Home</a>
    </body></html>
    '''
    rows = parse_igod_organizations_html(sample_html, level="CENTRAL", ministry_or_state="Government of India")
    assert len(rows) == 2
    assert rows[0]["name"] == "Ministry of Road Transport and Highways"
    assert "9876543210" not in rows[1]["name"]
    assert "[REDACTED_MOBILE]" in rows[1]["name"]


def test_ogd_client_paginates_until_total() -> None:
    client = DataGovInClient(api_key="test_secret_key", page_size=2, min_delay_seconds=0)
    pages = [
        ({"total": 3, "records": [{"id": 1}, {"id": 2}]}, b'{"records":[1,2]}', "https://api.data.gov.in/resource/r1?api-key=test_secret_key&offset=0"),
        ({"total": 3, "records": [{"id": 3}]}, b'{"records":[3]}', "https://api.data.gov.in/resource/r1?api-key=test_secret_key&offset=2"),
    ]
    client.fetch_page = MagicMock(side_effect=pages)

    collected = list(client.iter_resource_pages("r1"))
    assert len(collected) == 2
    assert client.fetch_page.call_count == 2
    # API key must be redacted in provenance URL
    assert "test_secret_key" not in collected[0][2]
    assert "REDACTED" in collected[0][2]


def test_normalize_ocds_release() -> None:
    rel = {
        "ocid": "ocds-india-hp-001",
        "tender": {
            "id": "HP-PWD-2026-88",
            "title": "Strengthening of Shimla-Mandi Road",
            "status": "active",
            "value": {"amount": 25000000, "currency": "INR"},
            "tenderPeriod": {
                "startDate": "2026-12-01T10:00:00Z",
                "endDate": "2026-12-20T17:00:00Z",
            },
        },
    }
    norm = normalize_ocds_release(rel, default_state="Himachal Pradesh")
    assert norm is not None
    assert norm["official_ref_no"] == "HP-PWD-2026-88"
    assert norm["estimated_value_inr"] == Decimal("25000000.00")
    assert norm["state"] == "Himachal Pradesh"
