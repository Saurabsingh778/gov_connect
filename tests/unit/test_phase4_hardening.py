"""Unit tests for Phase 4: API Hardening, CORS parsing, Rate Limiting, and Readiness routes."""

import sys
import unittest

from app.core.config import Settings
from app.core.middleware import SlidingWindowRateLimiter


class TestPhase4Hardening(unittest.TestCase):
    def test_cors_origins_parsing(self) -> None:
        s = Settings(allowed_origins="https://govconnect.in, http://localhost:3000 , ")
        self.assertEqual(s.cors_origins, ["https://govconnect.in", "http://localhost:3000"])

    def test_sliding_window_rate_limiter_enforces_limit_and_recovers(self) -> None:
        limiter = SlidingWindowRateLimiter(max_requests=3, window_seconds=60)

        # First 3 requests within window succeed
        for expected_remaining in (2, 1, 0):
            allowed, remaining, retry = limiter.check("10.0.0.1", now=100.0)
            self.assertTrue(allowed)
            self.assertEqual(remaining, expected_remaining)
            self.assertEqual(retry, 0)

        # 4th request in same window is rejected
        allowed, remaining, retry = limiter.check("10.0.0.1", now=110.0)
        self.assertFalse(allowed)
        self.assertEqual(remaining, 0)
        self.assertGreaterEqual(retry, 1)

        # Different IP has its own independent bucket
        allowed_other, remaining_other, _ = limiter.check("10.0.0.2", now=110.0)
        self.assertTrue(allowed_other)
        self.assertEqual(remaining_other, 2)

        # After window expires (>160.0), original IP recovers
        allowed_after, remaining_after, _ = limiter.check("10.0.0.1", now=161.0)
        self.assertTrue(allowed_after)
        self.assertEqual(remaining_after, 2)

    def test_fastapi_exposes_health_and_ready_when_sqlalchemy_installed(self) -> None:
        if not hasattr(sys.modules.get("sqlalchemy"), "__version__"):
            try:
                import sqlalchemy  # noqa: F401
            except ImportError:
                self.skipTest("Real SQLAlchemy not installed in this test environment")
        from app.main import app

        paths = set(app.openapi()["paths"].keys())
        self.assertIn("/health", paths)
        self.assertIn("/ready", paths)


if __name__ == "__main__":
    unittest.main()
