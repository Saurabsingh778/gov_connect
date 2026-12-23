# GovConnect — Engineering Progress Tracker

**Last Updated:** 2026-12-22

**Repository:** `https://github.com/Saurabsingh778/gov_connect.git`

**Current Milestone:** Phase 10.2 (Contractor Award & Debarment Intelligence — CPPP AOC + Debarment Watchlists, Risk Scoring, Agency HHI Concentration & `/contractors` Explorer) Completed & Tested (124/124 pytest, 0 ruff errors)

## 1. Phase Roadmap Overview

| Phase | Scope | Status | Key Verification |
| ----- | ----- | ----- | ----- |
| **Phase 0** | Foundation, Docker stack (PostGIS + pgvector, Redis, MinIO), canonical schema, DPDP policy, golden fixtures | **Completed** | Alembic migrations applied; golden schema & PII tests passing |
| **Phase 1** | Core Ingestion (Waves 1–3) & Document Intelligence (PDF extraction, Indian date/currency parsing, DPDP scrubbing) | **Completed** | 17/17 unit tests; 803 rows ingested across 9 tables; idempotent re-runs |
| **Phase 2** | Corrigendum Matcher, Structured/Clause Diff Engine, Entity Graph (`entity_links`), FastAPI v1 & Redis Cache + State Backfill | **Completed** | 29/29 unit tests; 361 `entity_links` (35 project states backfilled across 18 states); live `/api/v1/*` verified |
| **Phase 3** | Interactive Next.js 15 Frontend (Widescreen Dashboard, 36-State Log-Scaled India Map, Tender/Project/Directory Explorers, Diff Viewer) | **Completed** | `tsc --noEmit` + `next build` clean; live UI verified against FastAPI v1 |
| **Phase 4** | v1.0 MVP Production Hardening (Dockerfiles, `docker-compose.prod.yml`, GitHub Actions CI, API rate-limiting, `/ready` probe, DB backups) | **Completed** | 32/32 pytest, `make web-build` clean, `make prod-build` (2/2 images built) |
| **Phase 5** | Intelligence Layer, Hybrid Semantic Search, Citation-Enforced Q&A, Smart Watchlists & Alerts, Sector/State Analytics, Issue Reporting & In-App CSV/PDF Viewer | **Completed** | Migration `0003` applied; hybrid vector + GIN FTS Q&A & live CSV/PDF modal verified |
| **Phase 6** | v2.0 Full Platform & Open Ecosystem (Connector SDK, Wave 4 Multi-State + Corrigenda, Scoped API Keys, CSV/GeoJSON Exports, HMAC Webhooks, Tiered Scheduler & EN/Hindi UI) | **Completed** | Migration `0004` applied; `/developer` portal, HMAC webhooks & Wave 4 corrigenda verified |
| **Phase 7** | Public Money Flow Intelligence (Union Budget Earning → Loans → Allocation → Spend, Quarterly CGA Burn, RBI/Multilateral Debt, DBT/PFMS Tranches & `/money-flow` UI) | **Completed** | Migration `0005` applied; Wave 5 SDK connector (`FY2024-25`–`FY2026-27`), `/api/v1/finance/*` & `/money-flow` UI |
| **Phase 7.2** | Deep 10-Year Money Flow (`FY17–FY27`), 3-Tier Major Head Drill-Down, SVG Sankey, Interactive Multi-Year Comparator & 28-State FC Devolution | **Completed** | Migration `0006_phase7_deep_money_flow` applied; 10-year 100-paise balance & 28-state FC tests passing |
| **Phase 8** | DPDP-Compliant Public Employee & Workforce Strength Intelligence (Sanctioned vs. Filled Strength, Pay/Pension Flow Links, Civil Lists & Multi-Year Comparator) | **Completed** | Migration `0007_phase8_public_workforce` applied; Wave 6 SDK connector (`make wave6`), `/api/v1/workforce/*` & live `/workforce` UI verified |
| **Phase 9** | Universal Live Civic Scraper Engine (PIB, RBI, CAG, DoPT/PESB), `scraped_signals` & `scraper_runs`, Auto-Linked `entity_links` & `/scrapers` Mission Control UI | **Completed** | Migration `0008_phase9_live_scrapers` applied; 4/4 live scrapers (`200 OK`), navbar spacing fix verified |
| **Phase 9.2** | Expanded 7-Portal Live Scraper Fleet (+ CPPP/GeM Tenders, PRS Parliament Bills, Gazette/Supreme Court) & Bidirectional Hindi ↔ English Translation Engine | **Completed** | 73/73 pytest, **6/7** portals `LIVE_RSS`/`LIVE_HTTP` (**108 signals** indexed, **547 total** search chunks) |
| **Phase 9.3** | UI & Cross-Wiring Upgrade (Homepage Live Civic Pulse, Unified 36-State Intelligence Drill-Down, Signal Detail & Entity Graph Drawer, Wave 7 → Phase 5 Watchlist Auto-Alerts + Navbar Badge) | **Completed** | **81/81** pytest, `make lint` clean, `make web-build` clean (`/states/[state]` added); light-theme contrast verified |
| **Phase 9.4** | API Security & Rate-Limit Hardening + Centralized Data Provenance (`OFFICIAL` / `ESTIMATE` / `SAMPLE`) & Production Sample Guard | **Completed** | **91/91** pytest (`2.05s`), `make lint` (**0 errors**), `make web-build` clean; XFF & forged-key rate-limit bypasses closed |
| **Phase 10.1** | Parliamentary Q&A PDF Scraper (`sansad.in/ls`, `sansad.in/rs`) + Live CGA Monthly Accounts (`cga.nic.in`), Dynamic `ESTIMATE → OFFICIAL` Upgrades, Phase 5 RAG Q&A Citations & UI Integration | **Completed** | **104/104** pytest (`1.74s`), `make lint` (**0 errors**), `make web-build` clean; live `sansad_parliament_qa` (**9 workforce rows upgraded**) & `cga_monthly_accounts` (**28 CGA rows upserted, 28 annual flows upgraded**) |
| **Phase 10.2** | Contractor Award & Debarment Graph (`eprocure.gov.in` AOC & GeM DataTables Debarment API) + `/contractors` Explorer | **Completed (Live Verified)** | Migration `0009_phase10_contractors`, both `cppp_award_of_contract` & `debarment_watchlists` **`LIVE_HTTP` `200 OK` (`OFFICIAL`)**; **127/127** pytest, `next build` clean (15/15 routes) |
| **Phase 10.3** | District Drill-Down (PMGSY `omms.nic.in`, `mplads.gov.in`, `egramswaraj.gov.in`) + PARIVESH Clearances & NHAI 3A/3D Land Gazettes (`parivesh.nic.in`, `egazette.gov.in`) | **Completed** | Migration `0010_phase10_3_districts`, 14-portal registry, `/api/v1/districts/*` & `/api/v1/clearances/*`, `/clearances` UI + District Drill-Down on `/states/[state]`, **143/143** pytest, `make lint` **0 errors** |
| **Phase 10.4** | Live RBI Weekly SDL & G-Sec Borrowing Yields (`rbi.org.in` weekly SDL auctions) | **Planned** | State borrowing yields & spread telemetry wired into `/money-flow` & `/states/[state]` |
| **Phase 10.5** | Regulatory & Tribunal Orders (`cci.gov.in` bid-rigging orders, `greentribunal.gov.in` NGT stays, `cercind.gov.in` tariff rulings) | **Planned** | CCI cartel orders → Contractors/Tenders & NGT stays → Projects/PARIVESH |
| **Phase 10.6** | 9/9 Live Portal Parity (`gazette_sc_notices` live feed) & Production Deployment Ops | **Planned** | `docker-compose.prod.yml` with `APP_ENV=production`, `ADMIN_API_KEY`, `TIER_1_HOURLY` scheduler & HMAC webhook monitoring |

## 2. Completed Work Breakdown

### Phases 0–6: Foundation, Ingestion, Diff Engine, Frontend, Hardening, Intelligence & Open Ecosystem
* Monorepo (`apps/api`, `apps/web`, `services/*`, `infra`, `docs`, `tests`), PostgreSQL 16 (PostGIS + pgvector), Redis, MinIO, DPDP Act 2023 PII scrubber, and Alembic migrations `0001`–`0004`.
* Waves 1–4 ingestion (LGD 36 States/UTs, IGOD 232 departments, `data.gov.in` OGD, CPPP/CivicDataLab tenders, World Bank India projects, Cabinet Secretariat directory, multi-state OCDS corrigenda).
* Corrigendum Matcher, Clause/Field Diff Calculator, `entity_links` graph, Hybrid Semantic Search & Citation-Enforced Q&A, Smart Watchlists with HMAC-SHA256 webhooks, in-app CSV/PDF Document Viewer, Scoped Developer API Keys (`600 req/min`), and tiered scheduler (`TIER_1_HOURLY`, `TIER_2_DAILY`, `TIER_3_WEEKLY`).

### Phase 7 & 7.2: Deep 10-Year Public Money Flow Intelligence
* **Migrations:** `0005_phase7_money_flow`, `0006_phase7_deep_money_flow`.
* **Wave 5 Connector (`services/connectors/wave5/`):** 10-year Union Budget ledger (`FY2017-18`–`FY2026-27`), 3-tier `Pool → Ministry/Demand for Grant → Major Head Code` accounting hierarchy, quarterly CGA fiscal burn, RBI/multilateral sovereign debt instruments, DBT/PFMS/SNA disbursement tranches, and 28-State 14th→15th→16th Finance Commission devolution transfers (tagged `ESTIMATE` unless loaded from an external official feed).
* **API & UI:** `/api/v1/finance/*`, `/api/v1/exports/finance`, and interactive `/money-flow` explorer with SVG Sankey diagram.

### Phase 8: DPDP-Compliant Public Employee & Workforce Strength Intelligence
* **Migration:** `0007_phase8_public_workforce` — extended `official_directory` and added `workforce_strength`, `pay_pension_outflows` (linked directly to Phase 7 `fiscal_flows`), and `public_posting_circulars`.
* **Wave 6 SDK Connector (`services/connectors/wave6/workforce_connector.py`):** Ingests sanctioned vs. filled vs. vacant strength across Central Ministries and States by Group (`A/B/C`) across `FY2022-23`–`FY2026-27`, 10-year Pay & Pension share of revenue expenditure, DPDP-scrubbed nodal officer civil lists, and public transfer/posting circulars auto-linked into `entity_links` (tagged `ESTIMATE` unless loaded from an external official feed).
* **API & UI:** `/api/v1/workforce/*`, `/api/v1/exports/workforce`, Phase 5 Q&A indexing, and 4-tab `/workforce` explorer.

### Phase 9 & 9.2: Autonomous 7-Portal Live Civic Scraper Fleet & Bidirectional HI ↔ EN Translation
* **Migration:** `0008_phase9_live_scrapers` — added `scraped_signals` and `scraper_runs`.
* **Universal Polite Scraper Engine (`services/scrapers/engine.py`) & 7 Portals (`services/scrapers/portals.py`):** PIB (`LIVE_RSS`), RBI (`LIVE_RSS`), CAG (`LIVE_HTTP`), DoPT/PESB (`LIVE_HTTP`), CPPP/GeM (`LIVE_HTTP`), PRS Parliament Bills (`LIVE_HTTP`), and Official Gazette/Supreme Court.
* **Bidirectional Hindi ↔ English Translator (`services/scrapers/translator.py`):** Automatic Devanagari/Latin script detection, live GTX translation + offline Indian civic glossary fallback, `POST /api/v1/scrapers/translate` & `/translate-batch`, and bilingual feed controls on `/scrapers`.

### Phase 9.3: UI & Cross-Wiring Upgrade
* **Live Civic Pulse (`apps/web/src/components/LiveCivicPulse.tsx`):** Breaking-signals strip on `/` (PIB Cabinet, CAG Red-Flags, PRS Bills, GeM/CPPP) with portal filter pills, high-contrast light cards, and click-to-inspect drawer wiring.
* **Unified State Intelligence Drill-Down (`GET /api/v1/geo/states/{state_name}/intelligence`, `StateIntelligenceView.tsx`, `StateIntelligenceDrawer.tsx`, `/states/[state]`):** Clicking any state on the 36-State India Map opens a unified view combining Phase 7.2 FC Devolution, Phase 8 Workforce Vacancies, State Projects/Tenders, and Phase 9.2 Live Scraped Signals.
* **Signal Detail & Entity Graph Drawer (`GET /api/v1/scrapers/signals/{signal_id}/detail`, `SignalDetailDrawer.tsx`):** Slide-over on `/scrapers` and `/` showing linked Ministry `fiscal_flows`, workforce strength, related tenders, resolved `entity_links`, and side-by-side Original vs. Hindi/English translation.
* **Wave 7 → Phase 5 Watchlist Auto-Alerts (`services/intelligence/watchlist_engine.py`, `Navbar.tsx`):** `persist_scraped_batch` automatically evaluates newly scraped signals against active watchlists (`ALL` / `SCRAPED_SIGNAL`) and updates the live unread alert badge in the Navbar.

### Phase 9.4: API Security, Rate-Limit Hardening & Data Provenance Guard
* **Scoped API Authentication (`apps/api/app/core/auth.py`, `api_keys.py`):** Added `write:scrapers`, `write:webhooks`, and `admin:keys` scopes; enforced `require_admin_key` on `/developer/keys`, `require_scope("write:webhooks")` on `/watchlists/{id}/dispatch-webhook`, `require_scope("write:watchlists")` on watchlist/alert mutations, `require_scope("write:scrapers")` on `/scrapers/{run,translate,translate-batch}`, and optional `read:exports` scope validation on `/exports/*`. Added Active API / Admin Key bar on `/developer`.
* **Rate-Limit Bypass Fixes (`apps/api/app/core/middleware.py`, `config.py`, `main.py`):**
  * `resolve_client_ip()` ignores `X-Forwarded-For` unless `TRUST_PROXY_HEADERS=true` and peer IP is in `TRUSTED_PROXY_IPS` (right-to-left hop walk).
  * `RateLimitMiddleware` verifies API keys before granting per-key quotas; forged `gc_live_` keys are charged to the strict per-IP bucket (`401` under IP limit, `429` once exceeded).
* **Centralized Data Provenance & Production Guard (`services/connectors/provenance.py`, `ProvenanceBadge.tsx`):**
  * Every record is explicitly classified as `OFFICIAL`, `ESTIMATE`, or `SAMPLE` (zero DB migrations) and badged across the UI (`LiveCivicPulse`, `SignalDetailDrawer`, `StateIntelligenceView`, `/scrapers`, `/tenders`, `/money-flow`, `/workforce`).
  * `APP_ENV=production` and scheduled worker runs (`TIER_1_HOURLY`) block `SAMPLE` ingestion (`SKIPPED_NO_OFFICIAL_FEED` for Wave 4 without `WAVE4_FEED_FILE`; `LIVE_FAILED` with 0 saved signals when live scrapers fail) and exclude `SAMPLE` records from API responses.
  * Removed `datetime.now(timezone.utc)` stamping from all 7 scraper fallback generators (`published_at=None`).

### Phase 10.1: Parliamentary Q&A PDF Scraper (`sansad.in`) + Live CGA Monthly Accounts (`cga.nic.in`)
* **Parliamentary Q&A Scraper (`services/scrapers/parliament_qa.py`, `sansad_parliament_qa`):** Pools 4 pages (`400` recent 18th Lok Sabha questions covering the full weekly ministry rotation) from `sansad.in/api_ls/question/qetFilteredQuestionsAns` plus Rajya Sabha Government Assurances, prioritizes core workforce/vacancy ministries (`Railways`, `Home Affairs`, `Defence`, `DoPT`, `Finance`, `Communications`, `Health`, `Education`), downloads Ministry-signed PDFs (`pdfplumber` + multi-row annexure header parsing), DPDP-scrubs content, and upgrades matching `workforce_strength` rows (`ESTIMATE` → `OFFICIAL`, **9 rows upgraded live**) strictly from live non-fallback runs.
* **Live CGA Monthly Accounts Scraper (`services/scrapers/cga_accounts.py`, `cga_monthly_accounts`):** Scrapes Controller General of Accounts (`cga.nic.in/MonthlyReport/Published/{month}/{fy}.aspx`), automatically follows embedded `/writereaddata/MonthAccount/.../DATA*.htm` iframes, parses serial-numbered *Union Government Accounts at a Glance* tables & Provisional Accounts, and upgrades `fiscal_flows` (**28 CGA rows upserted & 28 annual flows upgraded live**) from `ESTIMATE` to `OFFICIAL` strictly from live non-fallback runs.
* **Engine, Provenance & Phase 5 RAG Cross-Wiring:** Registered both portals in `SCRAPER_REGISTRY` (9 portals total), wired automatic `workforce_strength` / `fiscal_flows` upgrades + incremental `search_chunks` indexing in `services/scrapers/engine.py`, added dynamic collection/row provenance helpers in `services/connectors/provenance.py`, and upgraded `services/intelligence/rag_qa.py` to cite `PARLIAMENT_QA` and `CGA_MONTHLY_ACTUAL` records.
* **API & Frontend Updates:** Added `GET /api/v1/finance/cga-actuals`, dynamic `data_provenance` & `cga_actuals` on `/api/v1/finance/overview`, `official_disclosures_count` & dynamic provenance on `/api/v1/workforce/overview` and `/api/v1/geo/states/{state}/intelligence`, Live CGA Monthly Actuals strip on `/money-flow`, per-row provenance badges + official count on `/workforce`, and portal filters/badges on `/scrapers`, `LiveCivicPulse`, and `StateIntelligenceView`. Added `make phase10-1`.

## 3. Verified Live Metrics (2026-12-22)

* **Backend Tests (`make test`):** **104 passed, 0 failed** (`1.74s` on Python 3.11.18 / pytest 9.2.0) — including `test_phase10_1_parliament_cga.py` (12 tests), `test_ui_crosswiring_upgrade.py`, and `test_security_and_provenance.py`.
* **Lint (`make lint`):** `ruff check apps/api services tests` — **0 errors**.
* **Frontend Build (`make web-build`):** `tsc --noEmit` + `next build` clean across all **14 routes** (including `/money-flow`, `/workforce`, `/scrapers`, `/states/[state]`).
* **Phase 10.1 Live Cross-Wiring (`make phase10-1`):**
  * **`sansad_parliament_qa`:** `LIVE_HTTP` `200 OK` (`OFFICIAL`) — **20 live items**, **29 `entity_links`**, **`workforce_rows_upgraded: 9`**, `error_message: null`.
  * **`cga_monthly_accounts`:** `LIVE_HTTP` `200 OK` (`OFFICIAL`) — **4 live monthly reports** via `cga.nic.in` iframes, **`cga_rows_upserted: 28`**, **`annual_flows_upgraded: 28`**, `error_message: null`.
* **Live Scraper Fleet (`make wave7`):** **8/9 portals live (`200 OK`)** (`PIB`, `RBI`, `CAG`, `PESB`, `CPPP/GeM`, `PRS Bills`, `Parliament Q&A`, `CGA Monthly Accounts`).

## 4. Known Limitations

1. **Official Gazette / Supreme Court (`gazette_sc_notices`):** `sci.gov.in/notices-circulars/` returned HTTP `404` on the initial run; in production it records `LIVE_FAILED` (0 sample rows) until the active SCI/eGazette feed path is updated in Phase 10.6.
2. **DoPT `whats-new` SPA Shell:** `dopt.gov.in/whats-new` serves a JS-rendered shell; `dopt_pesb_postings` currently pulls live board vacancies and circulars directly from `pesb.gov.in`.
3. **Partial Baseline Estimates:** While Phase 10.1 dynamically upgrades active FY `fiscal_flows` (via live CGA actuals) and matching `workforce_strength` rows (via live Parliamentary Q&A PDFs) to `OFFICIAL`, historical 10-year Union Budget sub-heads and states/ministries without recent parliamentary vacancy replies remain transparently badged `ESTIMATE`.

## 5. Next Steps — Pending Phases (Phase 10.2–10.6 High-Moat Roadmap)

1. **Phase 10.2 — Contractor Award & Debarment Intelligence ("Follow the Contractor") [Next · Effort: Medium]:**
   * **Portals:** `eprocure.gov.in` Award of Contract (AOC) & Debarred Bidders, GeM suspended sellers, NHAI & Indian Railways banning circulars.
   * **Deliverables:** Alembic migration `0009_phase10_contractors` (`contractors`, `contract_awards`, `debarment_orders`), repeat-winner concentration analytics, cross-wiring `Tender ↔ Winning Contractor ↔ Debarment Order ↔ CAG Audit Red-Flag` in `entity_links`, instant Watchlist red-flag alerts, `/api/v1/contractors/*`, and `/contractors` explorer UI.
2. **Phase 10.3 — District Drill-Down & Environmental/Land Clearances [Effort: High]:**
   * **Portals:** `omms.nic.in` (PMGSY rural roads), `mplads.gov.in` (MP local works), `egramswaraj.gov.in` (Panchayat allocations), `parivesh.nic.in` (MoEFCC EC/FC/CRZ clearances), `egazette.gov.in` (NHAI Section 3A/3D land acquisition notices).
   * **Deliverables:** Extend the 36-State Map down to **780+ Districts** on `/states/[state]` and link `Clearance Stage → Land Gazette → CPPP Tender → Capex Project` to pinpoint infrastructure bottlenecks.
3. **Phase 10.4 — RBI Weekly SDL & G-Sec Borrowing Yields [Effort: Low–Med]:**
   * **Portals:** `rbi.org.in` weekly State Development Loan (SDL) & G-Sec auction result tables.
   * **Deliverables:** State-by-state borrowing cut-off yields, spreads over 10Y G-Sec, and live sovereign debt updates on `/money-flow` and `/states/[state]`.
4. **Phase 10.5 — Regulatory & Tribunal Orders [Effort: Medium]:**
   * **Portals:** `cci.gov.in` (Competition Commission bid-rigging/cartel orders), `greentribunal.gov.in` (NGT environmental stay orders), `cercind.gov.in` (power tariff rulings).
   * **Deliverables:** Cross-wire CCI cartel penalties into Tenders/Contractors and NGT stay orders into Projects/PARIVESH clearances.
5. **Phase 10.6 — 9/9 Live Portal Parity & Production Ops [Effort: Low–Med]:**
   * Flip `gazette_sc_notices` to `LIVE_HTTP` (9/9 live), wire official Wave 4 state OCDS feeds (`WAVE4_FEED_FILE`), and deploy `docker-compose.prod.yml` with `APP_ENV=production`, `ADMIN_API_KEY`, `TIER_1_HOURLY` scheduler, and HMAC webhook delivery monitoring.
