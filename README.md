# GovConnect — India Public-Data Intelligence Platform (v2.0 · Phase 9.2)

An independent, interactive public-data intelligence platform that aggregates, normalizes, cross-links, translates, and tracks Indian government tenders, public investment projects, Union Budget & State money flows, DPDP-compliant public workforce strength, and live multi-portal civic signals.

> **Non-Affiliation & DPDP Act 2023 Compliance:** GovConnect is an independent open civic-data platform not affiliated with any government agency. Private PII (Aadhaar, PAN, personal mobile numbers, personal emails) is automatically scrubbed before persistence; every record links back to its archived official source.

## Key Capabilities

- **Geospatial Dashboard (`/`)**: Interactive 36-State/UT log-scaled India map, KPI cards, and cross-linked project/tender leaderboards.
- **Public Money Flow Intelligence (`/money-flow`, Phase 7 & 7.2)**: 10-year Union Budget ledger (`FY2017-18`–`FY2026-27`), 3-tier `Pool → Demand for Grant → Major Head` drill-down, interactive SVG Sankey flow graph, 28-State 14th→15th→16th Finance Commission devolution comparator, quarterly CGA burn rates, and RBI/multilateral sovereign debt tracker.
- **Public Workforce & Pay Intelligence (`/workforce`, Phase 8)**: Strictly DPDP-compliant Sanctioned vs. Filled vs. Vacant strength by Ministry/State & Group (`A/B/C`), Pay & Pension outflow links to Phase 7 `fiscal_flows`, public transfer/posting circulars, nodal officer directories, and multi-year establishment comparator.
- **Live Autonomous Civic Scrapers + HI ↔ EN Translation (`/scrapers`, Phase 9 & 9.2)**:
  - **7 Live Government & Legislative Portals**:
    1. **PIB Press Releases** (`LIVE_RSS` — Cabinet approvals & ₹ Crore project sanctions)
    2. **RBI Press Releases** (`LIVE_RSS` — G-Sec/T-Bill/SDL sovereign debt auctions & monetary policy)
    3. **CAG Audit Reports** (`LIVE_HTTP` — performance & compliance audits with red-flag tagging)
    4. **DoPT & PESB Postings** (`LIVE_HTTP` — CPSE board selections, vacancies & civil list circulars)
    5. **CPPP & GeM Public Tenders** (`LIVE_HTTP` — active infrastructure & healthcare procurement notices)
    6. **PRS Parliament Bills** (`LIVE_HTTP` — active Parliament Bills & statutory amendments)
    7. **Official Gazette & Supreme Court Notices** (`LIVE_HTTP` / `FALLBACK_CACHE`)
  - **Bidirectional Hindi ↔ English Translation**: Automatic Devanagari/Latin script detection, live GTX translation + offline Indian civic glossary fallback, `POST /api/v1/scrapers/translate`, `POST /api/v1/scrapers/translate-batch`, and inline **English | हिन्दी | Original** feed controls.
- **Hybrid Semantic Search, Citation-Enforced Q&A & Watchlists (`/intelligence`, `/watchlists`, Phase 5)**: 256-dim vector + PostgreSQL GIN full-text search across tenders, projects, officials, fiscal flows, workforce, circulars, and live signals; in-app CSV/PDF provenance viewer; HMAC-SHA256 signed webhooks.
- **Open Data & Developer Portal (`/developer`, `/system`, Phase 6)**: Scoped `X-API-Key` lifecycle (`600 req/min`), CSV/JSON/GeoJSON bulk exports, pluggable Connector SDK, tiered scheduler (`TIER_1_HOURLY` / `TIER_2_DAILY` / `TIER_3_WEEKLY`), and bilingual `EN | हिं` UI.

## Repository Structure

```text
gov_connect/
├── apps/
│   ├── api/                 # FastAPI async backend, SQLAlchemy 2.0 models, Alembic migrations (0001–0008)
│   └── web/                 # Next.js 15 (React 18, TypeScript, Tailwind CSS) — 12 interactive pages
├── services/
│   ├── connectors/          # Pluggable Connector SDK + Waves 1–6 (LGD, IGOD, OGD, CPPP, World Bank, Budget, Workforce)
│   ├── scrapers/            # Phase 9.2 Universal Live Scraper Engine, 7 portal scrapers & HI<->EN translator
│   ├── doc_intel/           # PDF extraction, Indian date/INR parsing, geo extractor, DPDP PII scrubber
│   ├── diff_engine/         # Corrigendum matcher, clause/field diff calculator, entity_links graph builder
│   ├── intelligence/        # Hybrid embeddings, citation-enforced Q&A, watchlists, webhooks, document viewer
│   └── scheduler/           # Tiered background refresh worker
├── infra/                   # Docker init scripts, seed data, PostgreSQL backup script
├── docs/                    # DPDP policy, Connector SDK guide, Security/DR runbook, DB inventory
├── tests/                   # 73 unit & golden-fixture tests (Phases 0–9.2)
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

## Documentation

- [Project Plan & Roadmap](govconnect_project_plan.md)
- [Engineering Progress Tracker](progress.md)
- [DPDP Act 2023 Compliance Policy](docs/DPDP_COMPLIANCE_POLICY.md)
- [Connector SDK Guide](docs/CONNECTOR_SDK.md)
- [Security & Disaster Recovery Runbook](docs/SECURITY_AND_DR_RUNBOOK.md)
