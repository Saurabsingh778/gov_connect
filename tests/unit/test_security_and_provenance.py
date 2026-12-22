"""Unit & middleware tests for API authentication, rate-limit hardening, and data provenance guards."""

from __future__ import annotations

import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

# Ensure both repo root and apps/api are importable
REPO_ROOT = Path(__file__).resolve().parents[2]
API_DIR = REPO_ROOT / "apps" / "api"
for p in (str(REPO_ROOT), str(API_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from services.connectors.provenance import (  # noqa: E402
    PROVENANCE_ESTIMATE,
    PROVENANCE_OFFICIAL,
    PROVENANCE_SAMPLE,
    allow_sample_data,
    classify_signal_provenance,
    classify_tender_provenance,
    is_production_env,
)
from services.connectors.wave4.state_ocds_connector import ingest_multistate_tenders  # noqa: E402
from services.scrapers.portals import (  # noqa: E402
    _fallback_cag_items,
    _fallback_cppp_gem_items,
    _fallback_dopt_pesb_items,
    _fallback_gazette_sc_items,
    _fallback_pib_items,
    _fallback_prs_bills_items,
    _fallback_rbi_items,
)
from services.scrapers.cga_accounts import _fallback_cga_accounts_items  # noqa: E402
from services.scrapers.parliament_qa import _fallback_parliament_qa_items  # noqa: E402


class _DummyClient:
    def __init__(self, host: str) -> None:
        self.host = host


class _DummyRequest:
    def __init__(self, host: str, headers: dict[str, str] | None = None) -> None:
        self.client = _DummyClient(host)
        self.headers = headers or {}


class TestProvenanceAndProductionGuards(unittest.TestCase):
    def test_production_env_blocks_sample_data_by_default(self) -> None:
        with mock.patch.dict(os.environ, {"APP_ENV": "production"}, clear=False):
            os.environ.pop("ALLOW_SAMPLE_DATA", None)
            self.assertTrue(is_production_env())
            self.assertFalse(allow_sample_data())
            self.assertFalse(allow_sample_data(explicit=True))

    def test_production_env_allows_sample_only_when_explicitly_overridden(self) -> None:
        with mock.patch.dict(
            os.environ,
            {"APP_ENV": "production", "ALLOW_SAMPLE_DATA": "true"},
            clear=False,
        ):
            self.assertTrue(allow_sample_data())
            self.assertFalse(allow_sample_data(explicit=False))

    def test_development_env_respects_explicit_false(self) -> None:
        with mock.patch.dict(os.environ, {"APP_ENV": "development"}, clear=False):
            os.environ.pop("ALLOW_SAMPLE_DATA", None)
            self.assertFalse(is_production_env())
            self.assertTrue(allow_sample_data())
            self.assertFalse(allow_sample_data(explicit=False))

    def test_all_scraper_fallbacks_have_no_current_timestamp_and_are_tagged_sample(self) -> None:
        fallback_generators = (
            _fallback_pib_items,
            _fallback_rbi_items,
            _fallback_cag_items,
            _fallback_dopt_pesb_items,
            _fallback_cppp_gem_items,
            _fallback_prs_bills_items,
            _fallback_gazette_sc_items,
            _fallback_parliament_qa_items,
            _fallback_cga_accounts_items,
        )
        for gen in fallback_generators:
            items = gen()
            self.assertGreater(len(items), 0, f"{gen.__name__} returned empty list")
            for item in items:
                self.assertIsNone(
                    item.published_at,
                    f"{gen.__name__} ({item.external_id}) must not stamp current time on fallback sample",
                )
                self.assertEqual(item.metadata.get("data_provenance"), PROVENANCE_SAMPLE)
                self.assertTrue(item.metadata.get("is_sample"))
                self.assertEqual(
                    classify_signal_provenance(item.metadata, external_id=item.external_id),
                    PROVENANCE_SAMPLE,
                )

    def test_signal_and_tender_provenance_classifiers(self) -> None:
        self.assertEqual(
            classify_signal_provenance({"mode": "LIVE_RSS", "data_provenance": "OFFICIAL"}),
            PROVENANCE_OFFICIAL,
        )
        self.assertEqual(
            classify_signal_provenance({"mode": "FALLBACK_CACHE"}),
            PROVENANCE_SAMPLE,
        )
        self.assertEqual(
            classify_signal_provenance({}, external_id="PIB-FALLBACK-01"),
            PROVENANCE_SAMPLE,
        )
        self.assertEqual(
            classify_tender_provenance(source_code="wave4_multistate_ocds_sample"),
            PROVENANCE_SAMPLE,
        )
        self.assertEqual(
            classify_tender_provenance(source_code="cppp_central_tenders_feed"),
            PROVENANCE_OFFICIAL,
        )
        self.assertEqual(
            classify_tender_provenance(
                source_code="wave5_union_budget_money_flow",
                extracted_json={"data_provenance": "ESTIMATE"},
            ),
            PROVENANCE_ESTIMATE,
        )

    def test_wave4_skips_sample_bootstrap_when_disabled_or_in_production(self) -> None:
        res_explicit = ingest_multistate_tenders(None, feed_path=None, allow_sample=False)
        self.assertEqual(res_explicit["status"], "SKIPPED_NO_OFFICIAL_FEED")
        self.assertEqual(res_explicit["tenders_upserted"], 0)

        with mock.patch.dict(os.environ, {"APP_ENV": "production"}, clear=False):
            os.environ.pop("WAVE4_FEED_FILE", None)
            os.environ.pop("ALLOW_SAMPLE_DATA", None)
            res_prod = ingest_multistate_tenders(None, feed_path=None)
            self.assertEqual(res_prod["status"], "SKIPPED_NO_OFFICIAL_FEED")
            self.assertEqual(res_prod["tenders_upserted"], 0)


class TestApiKeysAndClientIpResolution(unittest.TestCase):
    def test_available_scopes_include_mutating_and_admin_scopes(self) -> None:
        from app.core.api_keys import AVAILABLE_SCOPES, DEFAULT_DEVELOPER_SCOPES

        self.assertIn("write:scrapers", AVAILABLE_SCOPES)
        self.assertIn("write:webhooks", AVAILABLE_SCOPES)
        self.assertIn("admin:keys", AVAILABLE_SCOPES)
        # Default scopes remain strictly read-only
        self.assertNotIn("admin:keys", DEFAULT_DEVELOPER_SCOPES)
        self.assertNotIn("write:scrapers", DEFAULT_DEVELOPER_SCOPES)

    def test_resolve_client_ip_ignores_spoofed_xff_by_default(self) -> None:
        # Import middleware helper cleanly even if starlette isn't installed in minimal envs
        try:
            from app.core.middleware import resolve_client_ip
        except ImportError:
            self.skipTest("starlette not installed in this environment")

        req = _DummyRequest(host="198.51.100.7", headers={"x-forwarded-for": "203.0.113.99"})
        self.assertEqual(resolve_client_ip(req, trust_proxy_headers=False), "198.51.100.7")

        # Even if trust_proxy_headers=True, untrusted peer cannot spoof X-Forwarded-For
        self.assertEqual(
            resolve_client_ip(req, trust_proxy_headers=True, trusted_proxy_ips={"10.0.0.1"}),
            "198.51.100.7",
        )

        # Trusted proxy peer: walk right-to-left skipping trusted proxies
        proxied_req = _DummyRequest(
            host="10.0.0.1",
            headers={"x-forwarded-for": "1.2.3.4, 203.0.113.55, 10.0.0.2"},
        )
        self.assertEqual(
            resolve_client_ip(
                proxied_req,
                trust_proxy_headers=True,
                trusted_proxy_ips={"10.0.0.1", "10.0.0.2"},
            ),
            "203.0.113.55",
        )


class TestRateLimitAndAuthIntegration(unittest.TestCase):
    @staticmethod
    def _make_verifier(valid_keys: dict[str, tuple[str, int]]):
        async def _verify(raw_key: str) -> tuple[bool, str | None, int | None]:
            if raw_key in valid_keys:
                bucket, limit = valid_keys[raw_key]
                return True, bucket, limit
            return False, None, None

        return _verify

    def _require_fastapi(self) -> tuple[types.ModuleType, types.ModuleType]:
        try:
            import fastapi
            from fastapi.testclient import TestClient

            return fastapi, TestClient  # type: ignore[return-value]
        except ImportError:
            self.skipTest("fastapi/httpx not installed in this environment")

    def test_rate_limit_cannot_be_bypassed_via_xff_or_forged_api_keys(self) -> None:
        fastapi, TestClient = self._require_fastapi()
        from app.core.middleware import RateLimitMiddleware

        test_app = fastapi.FastAPI()
        test_app.add_middleware(
            RateLimitMiddleware,
            max_requests=5,
            window_seconds=60,
            trust_proxy_headers=False,
            key_verifier=self._make_verifier({"gc_live_valid_key": ("verified-1", 10)}),
        )

        @test_app.get("/ping")
        async def ping() -> dict[str, bool]:
            return {"ok": True}

        client = TestClient(test_app)

        # 1. Spoofing 50 different X-Forwarded-For headers must still enforce limit=5
        xff_codes = [
            client.get("/ping", headers={"X-Forwarded-For": f"10.20.30.{i}"}).status_code
            for i in range(50)
        ]
        self.assertEqual(xff_codes.count(200), 5)
        self.assertEqual(xff_codes.count(429), 45)

        # 2. Fresh app: 50 forged gc_live_ keys must NEVER bypass IP limit (first 5 -> 401, rest -> 429)
        test_app2 = fastapi.FastAPI()
        test_app2.add_middleware(
            RateLimitMiddleware,
            max_requests=5,
            window_seconds=60,
            trust_proxy_headers=False,
            key_verifier=self._make_verifier({}),
        )

        @test_app2.get("/ping")
        async def ping2() -> dict[str, bool]:
            return {"ok": True}

        client2 = TestClient(test_app2)
        forged_codes = [
            client2.get("/ping", headers={"X-API-Key": f"gc_live_forged_{i:04d}"}).status_code
            for i in range(50)
        ]
        self.assertEqual(forged_codes.count(200), 0)
        self.assertEqual(forged_codes.count(401), 5)
        self.assertEqual(forged_codes.count(429), 45)

        # 3. Verified key gets its own quota (10), then 429 on 11th request
        valid_codes = [
            client.get("/ping", headers={"X-API-Key": "gc_live_valid_key"}).status_code
            for _ in range(11)
        ]
        self.assertEqual(valid_codes[:10], [200] * 10)
        self.assertEqual(valid_codes[10], 429)

    def test_sensitive_endpoints_require_api_key_authentication(self) -> None:
        _, TestClient = self._require_fastapi()
        try:
            from app.main import app
        except ImportError:
            self.skipTest("sqlalchemy/app dependencies not installed in this environment")

        client = TestClient(app)
        protected_calls = [
            ("GET", "/api/v1/developer/keys", None),
            ("POST", "/api/v1/developer/keys", {"name": "Unauthorized Key"}),
            ("DELETE", "/api/v1/developer/keys/00000000-0000-0000-0000-000000000001", None),
            ("POST", "/api/v1/watchlists", {"name": "Unauthorized Watchlist", "filter_query_json": {}}),
            ("DELETE", "/api/v1/watchlists/00000000-0000-0000-0000-000000000001", None),
            ("POST", "/api/v1/watchlists/00000000-0000-0000-0000-000000000001/dispatch-webhook", {"target_url": "https://example.com/hook"}),
            ("POST", "/api/v1/scrapers/run?scraper_code=pib_press_releases", None),
        ]
        for method, path, payload in protected_calls:
            resp = client.request(method, path, json=payload)
            self.assertEqual(
                resp.status_code,
                401,
                f"Expected 401 Unauthorized for unauthenticated {method} {path}, got {resp.status_code}",
            )


if __name__ == "__main__":
    unittest.main()
