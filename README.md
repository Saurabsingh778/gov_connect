# GovConnect — India Public-Data Intelligence Platform (v2.5 · Phase 10.4b)

An independent, interactive public-data intelligence platform that aggregates, normalizes, cross-links, translates, and tracks Indian government tenders, contractor awards & debarments, public investment projects, district-level works, environmental & land clearances, Union Budget & live CGA monthly actuals, DPDP-compliant public workforce strength, Parliamentary Q&A PDF disclosures, and live multi-portal civic signals.

> **Non-Affiliation, Data Provenance & DPDP Act 2023 Compliance:** GovConnect is an independent open civic-data platform not affiliated with any government agency. Private PII (Aadhaar, PAN, personal mobile numbers, personal emails) is automatically scrubbed before persistence; every record is explicitly tagged **`OFFICIAL`**, **`ESTIMATE`**, or **`SAMPLE`** in both the API and UI, and **`SAMPLE`** records are blocked in production (`APP_ENV=production`) and scheduled runs.

## Key Capabilities

- **Geospatial Dashboard & Live Civic Pulse (`/`)**: Real-time breaking-signals strip (Parliament Q&A, CGA Actuals, CPPP Awards, GeM Debarments, District Works, MoEFCC Clearances, NHAI Land Gazettes, PIB Cabinet decisions, CAG red-flags, PRS Bills) right on the homepage, interactive 36-State/UT log-scaled India map, KPI cards, and cross-linked project/tender leaderboards.
- **Unified State & District Intelligence Drill-Down (`/states/[state]` & Slide-Over Drawer, Phase 9.3 + 10.3 + 10.4)**: Clicking any state on the 36-State India Map opens a single intelligence view combining Phase 7.2 Finance Commission Devolution, **Phase 10.4 Live RBI SDL Borrowing Yields & 10Y G-Sec Spreads (bps)**, Phase 8/10.1 State Workforce Vacancies (with dynamic `OFFICIAL` provenance), **Phase 10.3 District Drill-Down** (eGramSwaraj rural works, MoEFCC clearances, NHAI Section 3A/3D land gazettes & bottleneck links), Projects/Tenders, and Live Scraped Signals.
- **Contractor Award & Debarment Graph (`/contractors`, Phase 10.2 · `LIVE_HTTP` `OFFICIAL`)**: Tracks winning contractors from live eProcure Award of Contract (AOC) notices and suspended/debarred entities from GeM's live DataTables API, computes repeat-winner concentration (HHI) and multi-factor risk scores (active debarment, awarded-while-debarred, single-bid flags, CAG red-flags), cross-links `Tender ↔ Winning Contractor ↔ Debarment Order ↔ CAG Audit` in `entity_links`, and triggers instant Watchlist red-flag alerts.
- **Environmental Clearances & Land Bottleneck Tracker (`/clearances`, Phase 10.3 · `LIVE_HTTP` `OFFICIAL`)**: Monitors MoEFCC EC/FC/CRZ clearance transfers (`environmentclearance.nic.in`), NHAI Section 3A/3D & RFCTLARR land acquisition gazettes (`egazette.gov.in`), and eGramSwaraj district works (`egramswaraj.gov.in`), detecting stalled clearances and tracing the full infrastructure bottleneck chain (`Clearance → Land Gazette 3A/3D → Tender → Capex Project`).
- **Public Money Flow Intelligence (`/money-flow`, Phase 7, 7.2, 10.1 & 10.4 · Dynamic `OFFICIAL` via Live CGA & RBI)**: 10-year Union Budget ledger (`FY2017-18`–`FY2026-27`), **Live CGA Monthly Accounts Actuals strip (`cga.nic.in`)** with `% of BE` burn progress bars (`GET /api/v1/finance/cga-actuals`), **Tab 5 Live RBI Weekly SDL & G-Sec Borrowing Yields (`rbi.org.in`)** with state-by-state cut-off yields, 10Y G-Sec bps spreads & CSV/JSON export (`GET /api/v1/finance/borrowing-yields`, `/api/v1/exports/borrowing-yields`), 3-tier `Pool → Demand for Grant → Major Head` drill-down, interactive SVG Sankey flow graph, 28-State 14th→15th→16th Finance Commission devolution comparator, and live-upgraded sovereign debt tracker.
- **Public Workforce & Pay Intelligence (`/workforce`, Phase 8 & 10.1 · Dynamic `OFFICIAL` via Parliament Q&A)**: Strictly DPDP-compliant Sanctioned vs. Filled vs. Vacant strength by Ministry/State & Group (`A/B/C`) dynamically upgraded by Ministry-signed Lok Sabha & Rajya Sabha Q&A PDFs, Pay & Pension outflow links to Phase 7 `fiscal_flows`, public transfer/posting circulars, nodal officer directories, and multi-year establishment comparator.
- **Live Autonomous Civic Scrapers + Official Proof Vault + Entity Graph Drawer + HI ↔ EN Translation (`/scrapers`, Phase 9–10.4b)**:
  - **15 Registered Government & Legislative Portals (`14/15` Live Verified `LIVE_RSS` / `LIVE_HTTP` `OFFICIAL`)**:
    1. **PIB Press Releases** (`LIVE_RSS` — Cabinet approvals & ₹ Crore project sanctions)
    2. **RBI Press Releases** (`LIVE_RSS` — G-Sec/T-Bill/SDL sovereign debt auctions & monetary policy)
    3. **CAG Audit Reports** (`LIVE_HTTP` — performance & compliance audits with red-flag tagging)
    4. **DoPT & PESB Postings** (`LIVE_HTTP` — CPSE board selections, vacancies & civil list circulars)
    5. **CPPP & GeM Public Tenders** (`LIVE_HTTP` — active infrastructure & healthcare procurement notices)
    6. **PRS Parliament Bills** (`LIVE_HTTP` — active Parliament Bills & statutory amendments)
    7. **Official Gazette & Supreme Court Notices** (pending live feed parity in Phase 10.6; fails cleanly as `LIVE_FAILED` in production if unreachable)
    8. **Parliamentary Q&A — Lok Sabha & Rajya Sabha (`sansad.in`)** (`LIVE_HTTP` — pools 400 recent 18th Lok Sabha questions + Rajya Sabha assurances, parses Ministry-signed PDFs & multi-row annexure tables, upgrades `workforce_strength` to `OFFICIAL`)
    9. **Live CGA Monthly Accounts (`cga.nic.in`)** (`LIVE_HTTP` — follows `/writereaddata/MonthAccount/.../DATA*.htm` iframes for YTD Union Receipts, Capex Burn, Fiscal Deficit & Provisional Accounts, upgrades `fiscal_flows` to `OFFICIAL`)
    10. **CPPP Award of Contract (`eprocure.gov.in`)** (`LIVE_HTTP` — live tender result awards, winning bidders & contract values)
    11. **GeM & Agency Debarment Watchlists (`gem.gov.in`)** (`LIVE_HTTP` — live GeM DataTables JSON API for buyer-specific debarments & overall suspensions)
    12. **District Works Portals (`egramswaraj.gov.in`)** (`LIVE_HTTP` — live state/panchayat ongoing activity JSON feed for FY2026-27)
    13. **MoEFCC / PARIVESH Clearances (`environmentclearance.nic.in`)** (`LIVE_HTTP` — live Environmental Clearance vesting/transfer disclosures with proposal, state, district & grant/transfer dates)
    14. **NHAI & Land Acquisition Gazettes (`egazette.gov.in`)** (`LIVE_HTTP` — Section 3A/3D & RFCTLARR highway corridor gazette notices)
    15. **RBI Weekly SDL & G-Sec Borrowing Yields (`rbi.org.in`)** (`LIVE_HTTP` — RBI Debt Manager index `FS_PressRelease.aspx?fn=2757`, weekly state SDL & Central G-Sec cut-off yields, 10Y G-Sec bps spreads & live `public_debt_instruments` upgrades)
  - **Official Proof & Document Evidence Harvester (`proof_documents`, Phase 10.4b)**: Automatically discovers, magic-byte verifies, DPDP-scrubs, and archives official proof attachments (`PDF`, `CSV`, `TXT`, `XLSX`, `DOCX`, `XML`, `JSON`) across all 15 portals (`178` verified proofs / `232.2 MB` live archived), wires `HAS_OFFICIAL_PROOF` edges in `entity_links`, upgrades `scraped_signals.source_doc_id`, indexes `PROOF_DOCUMENT` into Phase 5 RAG Q&A, and renders proofs inline via the **Proof Vault** tab and `DocumentViewerModal`.
  - **Signal Detail & Entity Graph Slide-Over**: Clicking any live signal opens its linked Ministry budget (`fiscal_flows`), workforce strength, related tenders, resolved entity graph links, and side-by-side Original vs. Hindi/English translation.
  - **Bidirectional Hindi ↔ English Translation**: Automatic Devanagari/Latin script detection, live GTX translation + offline Indian civic glossary fallback, `POST /api/v1/scrapers/translate`, `POST /api/v1/scrapers/translate-batch`, and inline **English | हिन्दी | Original** feed controls.
- **Hybrid Semantic Search, Citation-Enforced Q&A & Auto-Alert Watchlists (`/intelligence`, `/watchlists`, Phase 5 + 9.3 + 10.1–10.4b)**: 256-dim vector + PostgreSQL GIN full-text search across 16 entity domains (tenders, projects, officials, fiscal flows, workforce, pay/pension, circulars, live signals, contractors, contract awards, debarments, district works, environmental clearances, land gazettes, sovereign yield auctions, and verified official proof documents); Wave 7 live signals automatically evaluate against Watchlists (including `contractor`, `debarment`, `district`, `stalled_clearances_only`, and `min_spread_bps` filters) and update the unread counter badge in the Navbar; in-app CSV/PDF provenance viewer; HMAC-SHA256 signed webhooks.
- **Scoped API Security, Hardened Rate Limiting & Open Data Portal (`/developer`, `/system`, Phase 6 + 9.4)**:
  - Scope-enforced `X-API-Key` / `Authorization: Bearer` authentication on mutating and admin routes (`admin:keys`, `write:watchlists`, `write:webhooks`, `write:scrapers`) plus optional `read:exports` validation on bulk CSV/JSON/GeoJSON exports.
  - Spoof-resistant sliding-window rate limiter: ignores `X-Forwarded-For` unless `TRUST_PROXY_HEADERS=true` and peer IP is in `TRUSTED_PROXY_IPS`; rejects forged `gc_live_` keys against the strict per-IP bucket (`401` under IP limit, `429` once exceeded).
  - Pluggable Connector SDK, tiered scheduler (`TIER_1_HOURLY` / `TIER_2_DAILY` / `TIER_3_WEEKLY`), and bilingual `EN | हिं` UI.

## Repository Structure

```text
gov_connect/
├── apps/
│   ├── api/                 # FastAPI async backend, auth/rate-limit middleware, SQLAlchemy 2.0 models, Alembic migrations (0001–0012)
│   └── web/                 # Next.js 15 (React 18, TypeScript, Tailwind CSS) — 16 routes + provenance badges & drawers
├── services/
│   ├── connectors/          # Pluggable Connector SDK, centralized provenance guard, Waves 1–6
│   ├── scrapers/            # Universal Live Scraper Engine, 15 portal scrapers (Phases 9–10.4), Official Proof Harvester (10.4b) & HI<->EN translator
│   ├── doc_intel/           # PDF extraction, Indian date/INR parsing, geo extractor, DPDP PII scrubber
│   ├── diff_engine/         # Corrigendum matcher, clause/field diff calculator, entity_links graph builder
│   ├── intelligence/        # Hybrid embeddings, citation-enforced Q&A, watchlists (incl. live signal matching), webhooks, doc viewer
│   └── scheduler/           # Tiered background refresh worker (sample-disabled by default)
├── infra/                   # Docker init scripts, seed data, PostgreSQL backup script
├── docs/                    # DPDP policy, Connector SDK guide, Security/DR runbook, DB inventory
├── tests/                   # 161 unit, middleware & golden-fixture tests (Phases 0–10.4b)
├── docker-compose.yml       # Local Postgres (PostGIS + pgvector), Redis, MinIO
├── docker-compose.prod.yml  # Full 5-service production stack (+ scheduler worker)
├── ruff.toml                # FastAPI/Python 3.11 lint config
└── Makefile                 # One-command dev, migration, ingestion, scraping, Phase 10.1–10.4b, test, lint & build targets
```

## Quick Start (Local Stack)

1. **Configure environment & boot infrastructure** (PostgreSQL 16 + PostGIS + pgvector, Redis, MinIO):
   ```bash
   cp .env.example .env
   make up
   ```
2. **Install Python backend dependencies & apply migrations (`0001`–`0012`)**:
   ```bash
   pip install -r apps/api/requirements.txt
   make migrate
   ```
3. **Seed & run ingestion waves + live scrapers + Phase 10.1–10.4b Official Cross-Wiring, Proof Harvesting & Phase 5 search indexing**:
   ```bash
   make seed && make wave1 && make wave2 && make wave3 && make wave4 && make wave5 && make wave6 && make wave7
   make phase10-1 && make phase10-2 && make phase10-3 && make phase10-4 && make harvest-proofs && make phase2 && make phase5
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

## Phase 10 Vertical Roadmap

| Phase | Vertical & Target Portals | Cross-Wiring Outcome | Status |
| --- | --- | --- | --- |
| **Phase 10.1** | Parliamentary Q&A PDFs (`sansad.in/ls`, `sansad.in/rs`) + Live CGA Monthly Accounts (`cga.nic.in`) | Flips `/money-flow` & `/workforce` to `OFFICIAL` actuals; feeds Phase 5 RAG Q&A | **Completed (Live Verified)** |
| **Phase 10.2** | **Contractor Award & Debarment Graph** (`eprocure.gov.in` AOC, GeM `POST /defaulter/get_seller_data`) | `contractors`, `contract_awards`, `debarment_orders` + `/contractors` explorer linking Tender ↔ Contractor ↔ Debarment ↔ CAG Audit + Watchlist red-flag alerts | **Completed (Live Verified)** |
| **Phase 10.3** | **District Drill-Down & Environmental/Land Clearances** (`egramswaraj.gov.in`, `environmentclearance.nic.in`, `egazette.gov.in` NHAI 3A/3D) | `district_works`, `environmental_clearances`, `land_gazette_notices` + `/clearances` & District Drill-Down on `/states/[state]` tracing Clearance → Land Gazette → Tender → Capex Project | **Completed (Live Verified)** |
| **Phase 10.4** | **RBI Weekly SDL / G-Sec Borrowing Yields** (`rbi.org.in` weekly SDL & G-Sec auction results) | `sovereign_yield_auctions` + live `public_debt_instruments` upgrades (`30/30` live), state spread leaderboard on `/money-flow` & `/states/[state]` | **Completed (Live Verified)** |
| **Phase 10.4b** | **Official Proof & Document Evidence Harvester** (All 15 portals — PDF, CSV, TXT, XLSX, DOCX, XML, JSON) | `proof_documents` (`0012`), magic-byte verification, DPDP PII scrubbing, `HAS_OFFICIAL_PROOF` entity links, `PROOF_DOCUMENT` RAG indexing, Proof Vault & inline PDF viewer (`178` live proofs / `232.2 MB`) | **Completed (Live Verified)** |
| **Phase 10.5** | **Regulatory & Tribunal Orders** (`cci.gov.in` bid-rigging orders, `greentribunal.gov.in` NGT stays, `cercind.gov.in` tariff rulings) | Cross-wires CCI cartel orders → Tenders/Contractors and NGT stay orders → Projects/Clearances | **Planned (Next)** |
| **Phase 10.6** | **Full 15/15 Live Portal Parity & Production Ops** (`gazette_sc_notices` live feed, `docker-compose.prod.yml`, `TIER_1_HOURLY` worker, HMAC alert monitoring) | Full 15/15 `LIVE_HTTP`/`LIVE_RSS` parity and hardened production deployment | **Planned** |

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
