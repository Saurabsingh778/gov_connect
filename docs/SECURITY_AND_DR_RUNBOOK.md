# GovConnect v2.0 — Security, Load Testing & Disaster Recovery Runbook

## 1. Security Controls (OWASP API Top 10 Alignment)

| Control | Implementation |
| :--- | :--- |
| **API Key Storage** | Plaintext `gc_live_*` keys are shown once at creation; PostgreSQL stores only `key_prefix` and SHA-256 `key_hash`. |
| **Tiered Rate Limiting** | `RateLimitMiddleware` enforces sliding-window limits (`120 req/min` public IP, `600 req/min` `X-API-Key`) and returns `429` + `Retry-After`. |
| **Outbound Webhook SSRF Guard** | `services/intelligence/webhook_dispatcher.py` blocks `localhost`, loopback, link-local, and RFC 1918 private IPs by default (`WEBHOOK_ALLOW_PRIVATE_IPS=false`). |
| **Webhook Integrity** | All webhook payloads carry `X-GovConnect-Signature: sha256=<hmac>` signed with `WEBHOOK_SIGNING_SECRET` and verified via constant-time `hmac.compare_digest`. |
| **Security Headers** | `ObservabilityMiddleware` injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, and `X-Request-ID`. |
| **DPDP Act 2023 PII Scrubbing** | `services/doc_intel/pii_scrubber.py` strips Aadhaar, PAN, personal mobile numbers, and non-official emails before persistence. |

## 2. Load Testing (10x Spike Verification)

Run a quick 60-second concurrency benchmark against a running instance using `k6` or `ab`:

```bash
# Example with k6 (50 virtual users hitting read & export endpoints)
k6 run - << 'EOF'
import http from 'k6/http';
import { check, sleep } from 'k6';
export const options = { vus: 50, duration: '60s' };
export default function () {
  const r1 = http.get('http://localhost:8000/api/v1/geo/summary?level=state');
  const r2 = http.get('http://localhost:8000/api/v1/exports/tenders?format=geojson&limit=100');
  check(r1, { 'geo 200': (r) => r.status === 200 });
  check(r2, { 'export 200': (r) => r.status === 200 });
  sleep(0.5);
}
EOF
```

## 3. Backup & Disaster Recovery Procedure

1. **Automated Daily Backup:** Run `make backup-db` (wraps `infra/scripts/backup_postgres.sh` with 7-day gzip retention).
2. **Test Restore Verification:**
   ```bash
   gunzip -c backups/govconnect_YYYYMMDD_HHMMSS.sql.gz | docker compose exec -T postgres psql -U govconnect -d govconnect_restore_test
   ```
3. **Post-Restore Re-Index:** Run `make phase2 && make phase5` to rebuild entity graph links, Redis caches, and hybrid search chunks idempotently.
