# GovConnect — India Public-Data Intelligence Platform (v2.1 · Phase 9.4)

An independent, interactive public-data intelligence platform that aggregates, normalizes, cross-links, translates, and tracks Indian government tenders, public investment projects, Union Budget & State money flows, DPDP-compliant public workforce strength, and live multi-portal civic signals.

> **Non-Affiliation, Data Provenance & DPDP Act 2023 Compliance:** GovConnect is an independent open civic-data platform not affiliated with any government agency. Private PII (Aadhaar, PAN, personal mobile numbers, personal emails) is automatically scrubbed before persistence; every record is explicitly tagged **`OFFICIAL`**, **`ESTIMATE`**, or **`SAMPLE`** in both the API and UI, and **`SAMPLE`** records are blocked in production (`APP_ENV=production`) and scheduled runs.

## Key Capabilities

- **Geospatial Dashboard & Live Civic Pulse (`/`)**: Real-time breaking-signals strip (PIB Cabinet decisions, CAG red-flags, PRS Bills, GeM/CPPP tenders) right on the homepage, interactive 36-State/UT log-scaled India map, KPI cards, and cross-linked project/tender leaderboards.
- **Unified State Intelligence Drill-Down (`/states/[state]` & Slide-Over Drawer)**: Clicking any state on the 36-State India Map opens a single intelligence view combining Phase 7.2 Finance Commission Devolution, Phase 8 State Workforce Vacancies, Projects/Tenders, and Phase 9.2 Live Scraped Signals.
- **Public Money Flow Intelligence (`/money-flow`, Phase 7 & 7.2 · `ESTIMATE`)**: 10-year Union Budget ledger (`FY2017-18`–`FY2026-27`), 3-tier `Pool → Demand for Grant → Major Head` drill-down, interactive SVG Sankey flow graph, 28-State 14th→15th→16th Finance Commission devolution comparator, quarterly CGA burn rates, and RBI/multilateral sovereign debt tracker.
- **Public Workforce & Pay Intelligence (`/workforce`, Phase 8 · `ESTIMATE`)**: Strictly DPDP-compliant Sanctioned vs. Filled vs. Vacant strength by Ministry/State & Group (`A/B/C`), Pay & Pension outflow links to Phase 7 `fiscal_flows`, public transfer/posting circulars, nodal officer directories, and multi-year establishment comparator.
- **Live Autonomous Civic Scrapers + Entity Graph Drawer + HI ↔ EN Translation (`/scrapers`, Phase 9 & 9.2)**:
  - **7 Live Government & Legislative Portals**:
    1. **PIB Press Releases** (`LIVE_RSS` — Cabinet approvals & ₹ Crore project sanctions)
    2. **RBI Press Releases** (`LIVE_RSS` — G-Sec/T-Bill/SDL sovereign debt auctions & monetary policy)
    3. **CAG Audit Reports** (`LIVE_HTTP` — performance & compliance audits with red-flag tagging)
    4. **DoPT & PESB Postings** (`LIVE_HTTP` — CPSE board selections, vacancies & civil list circulars)
    5. **CPPP & GeM Public Tenders** (`LIVE_HTTP` — active infrastructure & healthcare procurement notices)
    6. **PRS Parliament Bills** (`LIVE_HTTP` — active Parliament Bills & statutory amendments)
    7. **Official Gazette & Supreme Court Notices** (`LIVE_HTTP`; fails cleanly as `LIVE_FAILED` in production if unreachable)
  - **Signal Detail & Entity Graph Slide-Over**: Clicking any live signal opens its linked Ministry budget (`fiscal_flows`), workforce strength, related tenders, resolved entity graph links, and side-by-side Original vs. Hindi/English translation.
  - **Bidirectional Hindi ↔ English Translation**: Automatic Devanagari/Latin script detection, live GTX translation + offline Indian civic glossary fallback, `POST /api/v1/scrapers/translate`, `POST /api/v1/scrapers/translate-batch`, and inline **English | हिन्दी | Original** feed controls.
- **Hybrid Semantic Search, Citation-Enforced Q&A & Auto-Alert Watchlists (`/intelligence`, `/watchlists`, Phase 5 + 9.3)**: 256-dim vector + PostgreSQL GIN full-text search across tenders, projects, officials, fiscal flows, workforce, circulars, and live signals; Wave 7 live signals automatically evaluate against Watchlists and update the unread counter badge in the Navbar; in-app CSV/PDF provenance viewer; HMAC-SHA256 signed webhooks.
- **Scoped API Security, Hardened Rate Limiting & Open Data Portal (`/developer`, `/system`, Phase 6 + 9.4)**:
  - Scope-enforced `X-API-Key` / `Authorization: Bearer` authentication on mutating and admin routes (`admin:keys`, `write:watchlists`, `write:webhooks`, `write:scrapers`) plus optional `read:exports` validation on bulk CSV/JSON/GeoJSON exports.
  - Spoof-resistant sliding-window rate limiter: ignores `X-Forwarded-For` unless `TRUST_PROXY_HEADERS=true` and peer IP is in `TRUSTED_PROXY_IPS`; rejects forged `gc_live_` keys against the strict per-IP bucket (`401` under IP limit, `429` once exceeded).
  - Pluggable Connector SDK, tiered scheduler (`TIER_1_HOURLY` / `TIER_2_DAILY` / `TIER_3_WEEKLY`), and bilingual `EN | हिं` UI.

## Repository Structure

```text
gov_connect/
├── apps/
│   ├── api/                 # FastAPI async backend, auth/rate-limit middleware, SQLAlchemy 2.0 models, Alembic migrations (0001–0008)
│   └── web/                 # Next.js 15 (React 18, TypeScript, Tailwind CSS) — 13 interactive pages + provenance badges & drawers
├── services/
│   ├── connectors/          # Pluggable Connector SDK, centralized provenance guard, Waves 1–6
│   ├── scrapers/            # Phase 9.2 Universal Live Scraper Engine, 7 portal scrapers & HI<->EN translator
│   ├── doc_intel/           # PDF extraction, Indian date/INR parsing, geo extractor, DPDP PII scrubber
│   ├── diff_engine/         # Corrigendum matcher, clause/field diff calculator, entity_links graph builder
│   ├── intelligence/        # Hybrid embeddings, citation-enforced Q&A, watchlists (incl. live signal matching), webhooks, doc viewer
│   └── scheduler/           # Tiered background refresh worker (sample-disabled by default)
├── infra/                   # Docker init scripts, seed data, PostgreSQL backup script
├── docs/                    # DPDP policy, Connector SDK guide, Security/DR runbook, DB inventory
├── tests/                   # 91 unit, middleware & golden-fixture tests (Phases 0–9.4)
├── docker-compose.yml       # Local Postgres (PostGIS + pgvector), Redis, MinIO
├── docker-compose.prod.yml  # Full 5-service production stack (+ scheduler worker)
├── ruff.toml                # FastAPI/Python 3.11 lint config
└── Makefile                 # One-command dev, migration, ingestion, scraping, test, lint & build targets
```

## Quick Start (Local Stack)

1. **Configure environment & boot infrastructure** (PostgreSQL 16 + PostGIS + pgvector, Redis, MinIO):
   ```bash
   cp .env.example .env
   make up
   ```
2. **Install Python backend dependencies & apply migrations (`0001`–`0008`)**:
   ```bash
   pip install -r apps/api/requirements.txt
   make migrate
   ```
3. **Seed & run ingestion waves + live scrapers + Phase 5 search indexing**:
   ```bash
   make seed && make wave1 && make wave2 && make wave3 && make wave4 && make wave5 && make wave6 && make wave7
   make phase2 && make phase5
   ```
4. **Start FastAPI backend & Next.js 15 frontend** (two terminals):
   ```bash
   make api          # http://localhost:8000 (OpenAPI docs at /docs)
   make web-install && make web   # http://localhost:3000
   ```
5. **Run full test suite, linter, and production web build**:
   ```bash
   make test && make lint && make web-build
   ```

## Production Security & Provenance Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `APP_ENV` | `development` | Set to `production` to block all `SAMPLE` ingestion & exclude `SAMPLE` records from API responses |
| `ADMIN_API_KEY` | `""` | Bootstrap secret granting `admin:keys` and write scopes for creating/revoking `gc_live_*` keys |
| `TRUST_PROXY_HEADERS` | `false` | Set to `true` only behind a reverse proxy listed in `TRUSTED_PROXY_IPS` |
| `TRUSTED_PROXY_IPS` | `""` | Comma-separated proxy peer IPs allowed to forward `X-Forwarded-For` |
| `WAVE4_FEED_FILE` | `""` | Path to official multi-state OCDS/CSV feed for Wave 4 scheduled runs |
| `ALLOW_SAMPLE_DATA` | unset | Override sample guard (defaults to `false` in production, `true` in development) |

## Documentation

- [Project Plan & Roadmap](govconnect_project_plan.md)
- [Engineering Progress Tracker](progress.md)
- [DPDP Act 2023 Compliance Policy](docs/DPDP_COMPLIANCE_POLICY.md)
- [Connector SDK Guide](docs/CONNECTOR_SDK.md)
- [Security & Disaster Recovery Runbook](docs/SECURITY_AND_DR_RUNBOOK.md)
