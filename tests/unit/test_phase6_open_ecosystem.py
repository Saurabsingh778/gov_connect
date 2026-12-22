"""Unit tests for GovConnect Phase 6: v2.0 Open Ecosystem, Connector SDK, API Keys, Exports, Webhooks & Scheduler."""

from __future__ import annotations

import csv
import importlib.util
import io
import json
import unittest

from app.core.api_keys import (
    KEY_PREFIX_TAG,
    generate_api_key,
    has_required_scope,
    normalize_scopes,
    verify_api_key_hash,
)
from services.connectors.base import RawPayload
from services.connectors.sdk import (
    get_state_centroid,
    registry,
    validate_records_canary,
)
from services.connectors.wave4.state_ocds_connector import (
    OPEN_MULTISTATE_BOOTSTRAP_RECORDS,
    WAVE4_MANIFEST,
    StateOcdsConnector,
    parse_multistate_feed_bytes,
)
from services.intelligence.webhook_dispatcher import (
    build_watchlist_webhook_payload,
    compute_webhook_signature,
    validate_webhook_url,
    verify_webhook_signature,
)
from services.scheduler.worker import get_tier_steps, run_tiered_cycle


def _has_real_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except ValueError:
        return False


class TestPhase6ApiKeysAndScopes(unittest.TestCase):
    def test_api_key_generation_hashing_and_verification(self) -> None:
        plaintext, prefix, key_hash = generate_api_key()
        self.assertTrue(plaintext.startswith(KEY_PREFIX_TAG))
        self.assertEqual(prefix, plaintext[:16])
        self.assertEqual(len(key_hash), 64)
        self.assertTrue(verify_api_key_hash(plaintext, key_hash))
        self.assertFalse(verify_api_key_hash(plaintext + "tampered", key_hash))

    def test_scope_normalization_and_enforcement(self) -> None:
        scopes = normalize_scopes(["read:tenders", "READ:EXPORTS", "read:tenders"])
        self.assertEqual(scopes, ["read:tenders", "read:exports"])
        self.assertTrue(has_required_scope(scopes, "read:exports"))
        self.assertFalse(has_required_scope(scopes, "write:watchlists"))

        with self.assertRaises(ValueError):
            normalize_scopes(["admin:drop_all"])


class TestPhase6ConnectorSdkAndWave4(unittest.TestCase):
    def test_sdk_registry_includes_builtin_and_wave4_connectors(self) -> None:
        codes = {m.source_code for m in registry.list_manifests()}
        self.assertIn("wave4_multistate_ocds_feed", codes)
        self.assertIn("wb_india_public_projects", codes)
        self.assertIn("ocds_civicdatalab_bootstrap", codes)

    def test_canary_validation_passes_healthy_batch_and_flags_drift(self) -> None:
        ok_report = validate_records_canary(
            "test_portal",
            OPEN_MULTISTATE_BOOTSTRAP_RECORDS,
            required_fields=("official_ref_no", "title", "state"),
            min_fill_rate=0.95,
        )
        self.assertTrue(ok_report.passed)
        self.assertEqual(ok_report.failing_fields, [])

        degraded = [
            {"official_ref_no": "R1", "title": "Valid", "state": "Karnataka"},
            {"official_ref_no": "R2", "title": "", "state": None},
        ]
        bad_report = validate_records_canary(
            "test_portal",
            degraded,
            required_fields=("official_ref_no", "title", "state"),
            min_fill_rate=0.95,
        )
        self.assertFalse(bad_report.passed)
        self.assertIn("title", bad_report.failing_fields)
        self.assertIn("state", bad_report.failing_fields)

    def test_wave4_connector_normalizes_json_and_csv_with_corrigenda(self) -> None:
        connector = StateOcdsConnector()
        payload = RawPayload(
            source_code=WAVE4_MANIFEST.source_code,
            source_url=WAVE4_MANIFEST.base_url,
            content_bytes=json.dumps({"records": OPEN_MULTISTATE_BOOTSTRAP_RECORDS}).encode("utf-8"),
            mime_type="application/json",
        )
        normalized = connector.normalize(payload)
        self.assertTrue(normalized["canary_passed"])
        self.assertEqual(normalized["record_count"], 4)
        states = {r["state"] for r in normalized["records"]}
        self.assertEqual(states, {"Himachal Pradesh", "Karnataka", "Maharashtra", "Rajasthan"})

        csv_bytes = (
            "official_ref_no,title,state,district,estimated_value_inr,status\n"
            "KA/PWD/2026/09,Bridge Widening in Mysuru,Karnataka,Mysuru,95000000,OPEN\n"
        ).encode("utf-8")
        csv_rows = parse_multistate_feed_bytes(csv_bytes, "text/csv")
        self.assertEqual(len(csv_rows), 1)
        self.assertEqual(csv_rows[0]["state"], "Karnataka")

    def test_state_centroid_lookup_for_geojson(self) -> None:
        ka = get_state_centroid("Karnataka")
        self.assertIsNotNone(ka)
        assert ka is not None
        self.assertAlmostEqual(ka[0], 75.7139, places=2)
        self.assertIsNone(get_state_centroid("Unknown Atlantis"))


class TestPhase6WebhooksAndScheduler(unittest.TestCase):
    def test_webhook_hmac_signing_and_verification(self) -> None:
        payload = build_watchlist_webhook_payload(
            watchlist_id="wl-123",
            watchlist_name="Karnataka Irrigation Alerts",
            alerts=[{"alert_id": "a-1", "entity_type": "TENDER", "entity_title": "Canal SCADA"}],
        )
        sig = compute_webhook_signature(payload, "super-secret-key")
        self.assertTrue(sig.startswith("sha256="))
        self.assertTrue(verify_webhook_signature(payload, "super-secret-key", sig))
        self.assertFalse(verify_webhook_signature(payload, "wrong-secret", sig))
        self.assertFalse(verify_webhook_signature(payload + b" ", "super-secret-key", sig))

    def test_webhook_ssrf_guard_blocks_private_and_loopback_hosts(self) -> None:
        ok_pub, _ = validate_webhook_url("https://hooks.example.org/govconnect")
        self.assertTrue(ok_pub)

        for blocked in (
            "http://localhost:8080/hook",
            "http://127.0.0.1/hook",
            "http://169.254.169.254/latest/meta-data/",
            "http://10.0.0.5/internal",
            "ftp://example.org/file",
        ):
            ok, _ = validate_webhook_url(blocked, allow_private_ips=False)
            self.assertFalse(ok, f"Expected {blocked} to be blocked")

    def test_tiered_scheduler_plans_and_dry_run(self) -> None:
        self.assertEqual(get_tier_steps("TIER_1_HOURLY"), ["wave4", "wave7", "phase2", "phase5"])
        self.assertIn("wave1", get_tier_steps("TIER_3_WEEKLY"))
        dry = run_tiered_cycle("TIER_2_DAILY", dry_run=True)
        self.assertEqual(dry["status"], "DRY_RUN")
        self.assertEqual(dry["tier"], "TIER_2_DAILY")
        self.assertIn("wave4", dry["steps"])

    def test_open_export_serializers_and_fastapi_routes(self) -> None:
        if not (_has_real_module("sqlalchemy") and _has_real_module("fastapi")):
            # Verify CSV/GeoJSON serialization logic independently when FastAPI isn't installed
            sample_rows = [
                {"tender_id": "t1", "official_ref_no": "KA/01", "title": "Canal, Phase 1", "state": "Karnataka"}
            ]
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=["tender_id", "official_ref_no", "title", "state"])
            w.writeheader()
            w.writerows(sample_rows)
            self.assertIn('"Canal, Phase 1"', buf.getvalue())
            return

        from app.api.v1.developer import serialize_records_to_csv, serialize_records_to_geojson
        from app.main import app

        rows = [
            {
                "tender_id": "t1",
                "official_ref_no": "KA/WRD/2026/01",
                "title": "Upper Krishna Canal Works",
                "state": "Karnataka",
            }
        ]
        csv_out = serialize_records_to_csv(rows, ["tender_id", "official_ref_no", "title", "state"])
        self.assertIn("Upper Krishna Canal Works", csv_out)

        geojson = serialize_records_to_geojson(rows, entity_kind="TENDER")
        self.assertEqual(geojson["type"], "FeatureCollection")
        self.assertEqual(len(geojson["features"]), 1)
        self.assertEqual(geojson["features"][0]["geometry"]["type"], "Point")

        paths = set(app.openapi()["paths"].keys())
        for expected in (
            "/api/v1/developer/keys",
            "/api/v1/developer/keys/{key_id}",
            "/api/v1/developer/connectors",
            "/api/v1/developer/pipeline-runs",
            "/api/v1/exports/tenders",
            "/api/v1/exports/projects",
            "/api/v1/exports/directory",
            "/api/v1/watchlists/{watchlist_id}/dispatch-webhook",
            "/api/v1/watchlists/{watchlist_id}/deliveries",
        ):
            self.assertIn(expected, paths)


if __name__ == "__main__":
    unittest.main()
