# GovConnect Public Connector SDK (v2.0)

The **GovConnect Connector SDK** (`services/connectors/sdk.py`) lets engineers and civic-tech contributors onboard a new central, state, PSU, or municipal portal in **under 1 day** with built-in schema-drift canary checks and automatic API catalog discovery.

## 1. Quickstart: Creating a New Portal Adapter

Subclass `BaseConnector` and decorate your adapter with `@register_connector(ConnectorManifest(...))`:

```python
from services.connectors.base import BaseConnector, RawPayload
from services.connectors.sdk import ConnectorManifest, register_connector, validate_records_canary

MANIFEST = ConnectorManifest(
    source_code="tn_eproc_open_feed",
    portal_name="Tamil Nadu Open Procurement Feed",
    base_url="https://tntenders.gov.in",
    tier="TIER_1_HOURLY",
    entity_kind="TENDER",
    states_covered=("Tamil Nadu",),
    supports_corrigenda=True,
    version="1.0.0",
    description="Open tender and corrigendum adapter for Tamil Nadu.",
)

@register_connector(MANIFEST)
class TamilNaduConnector(BaseConnector):
    async def fetch_index(self): ...
    async def fetch_detail(self, item): ...
    def normalize(self, payload: RawPayload):
        records = [...]  # parse raw bytes into canonical dicts
        canary = validate_records_canary(self.source_code, records)
        return {"canary_passed": canary.passed, "records": records}
    async def health_check(self) -> bool:
        return True
```

## 2. Schema-Drift Canary Assertions

Every adapter should call `validate_records_canary(source_code, records, required_fields=..., min_fill_rate=0.95)` before persisting rows to PostgreSQL. If any required field drops below the 95% fill-rate threshold due to upstream portal layout changes, ingestion halts safely without overwriting live verified records.

## 3. CLI & API Discovery

- List all registered connectors via CLI: `make sdk-list`
- Run Wave 4 multi-state ingestion (Himachal Pradesh, Karnataka, Maharashtra, Rajasthan + paired corrigenda): `make wave4`
- Inspect live registered adapters via API: `GET /api/v1/developer/connectors`
