# GovConnect — Engineering Progress Tracker

**Last Updated:** 2026-12-22

**Repository:** `https://github.com/Saurabsingh778/gov_connect.git`

**Current Milestone:** Phase 9.2 (7-Portal Live Autonomous Civic Scrapers + Bidirectional HI ↔ EN Translation) Completed & Verified Live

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
| **Phase 9.2** | Expanded 7-Portal Live Scraper Fleet (+ CPPP/GeM Tenders, PRS Parliament Bills, Gazette/Supreme Court) & Bidirectional Hindi ↔ English Translation Engine | **Completed** | **73/73** pytest (`1.07s`), `make lint` (**0 errors**), `make web-build` (**14/14 routes**), **6/7** portals `LIVE_RSS`/`LIVE_HTTP` (**108 signals** indexed, **547 total** search chunks) |

## 2. Completed Work Breakdown

### Phases 0–6: Foundation, Ingestion, Diff Engine, Frontend, Hardening, Intelligence & Open Ecosystem
* Monorepo (`apps/api`, `apps/web`, `services/*`, `infra`, `docs`, `tests`), PostgreSQL 16 (PostGIS + pgvector), Redis, MinIO, DPDP Act 2023 PII scrubber, and Alembic migrations `0001`–`0004`.
* Waves 1–4 ingestion (LGD 36 States/UTs, IGOD 232 departments, `data.gov.in` OGD, CPPP/CivicDataLab tenders, World Bank India projects, Cabinet Secretariat directory, multi-state OCDS corrigenda).
* Corrigendum Matcher, Clause/Field Diff Calculator, `entity_links` graph, Hybrid Semantic Search & Citation-Enforced Q&A, Smart Watchlists with HMAC-SHA256 webhooks, in-app CSV/PDF Document Viewer, Scoped Developer API Keys (`600 req/min`), and tiered scheduler (`TIER_1_HOURLY`, `TIER_2_DAILY`, `TIER_3_WEEKLY`).

### Phase 7 & 7.2: Deep 10-Year Public Money Flow Intelligence
* **Migrations:** `0005_phase7_money_flow`, `0006_phase7_deep_money_flow`.
* **Wave 5 Connector (`services/connectors/wave5/`):** 10-year Union Budget ledger (`FY2017-18`–`FY2026-27`), 3-tier `Pool → Ministry/Demand for Grant → Major Head Code` accounting hierarchy, quarterly CGA fiscal burn, RBI/multilateral sovereign debt instruments, DBT/PFMS/SNA disbursement tranches, and 28-State 14th→15th→16th Finance Commission devolution transfers.
* **API & UI:** `/api/v1/finance/*` (`/overview`, `/flow-graph`, `/history`, `/drilldown`, `/compare`, `/states`, `/timeline`, `/loans`, `/methods`), `/api/v1/exports/finance`, and interactive `/money-flow` explorer with SVG Sankey diagram.

### Phase 8: DPDP-Compliant Public Employee & Workforce Strength Intelligence
* **Migration:** `0007_phase8_public_workforce` — extended `official_directory` and added `workforce_strength`, `pay_pension_outflows` (linked directly to Phase 7 `fiscal_flows`), and `public_posting_circulars`.
* **Wave 6 SDK Connector (`services/connectors/wave6/workforce_connector.py`):** Ingests sanctioned vs. filled vs. vacant strength across Central Ministries and States by Group (`A/B/C`) across `FY2022-23`–`FY2026-27`, 10-year Pay & Pension share of revenue expenditure, DPDP-scrubbed nodal officer civil lists, and public transfer/posting circulars auto-linked into `entity_links`.
* **API & UI:** `/api/v1/workforce/*` (`/overview`, `/strength`, `/pay-pension`, `/circulars`, `/nodal-officers`, `/compare`), `/api/v1/exports/workforce`, Phase 5 Q&A indexing, and 4-tab `/workforce` explorer (verified live).

### Phase 9 & 9.2: Autonomous 7-Portal Live Civic Scraper Fleet & Bidirectional HI ↔ EN Translation
* **Migration:** `0008_phase9_live_scrapers` — added `scraped_signals` and `scraper_runs`.
* **Universal Polite Scraper Engine (`services/scrapers/engine.py`):** Respects `robots.txt`, retries with backoff, handles `.gov.in`/`.nic.in` intermediate SSL CA quirks safely, extracts `₹ Crore / Lakh / Lakh Crore` amounts, auto-tags Indian states via `geo_extractor`, scrubs PII pre-persistence, archives SHA-256 raw payloads, and auto-links signals into `entity_links`.
* **7 Registered Live Portals (`services/scrapers/portals.py`, `make wave7` / `make scrape-live`):**
  1. `pib_press_releases` (`LIVE_RSS`, `200 OK`) — Cabinet decisions & ₹ Crore project sanctions
  2. `rbi_press_releases` (`LIVE_RSS`, `200 OK`) — Sovereign G-Sec/T-Bill/SDL debt auctions & policy
  3. `cag_audit_reports` (`LIVE_HTTP`, `200 OK`) — Newly tabled CAG audits with `AUDIT_RED_FLAG` tagging
  4. `dopt_pesb_postings` (`LIVE_HTTP`, `200 OK`) — PESB CPSE board vacancies/recommendations & DoPT circulars
  5. `cppp_gem_tenders` (`LIVE_HTTP`, `200 OK`) — Active CPPP & GeM public procurement tenders
  6. `prs_parliament_bills` (`LIVE_HTTP`, `200 OK`) — Live Parliament Bills tracked on PRS BillTrack
  7. `gazette_sc_notices` (`LIVE_HTTP` / `FALLBACK_CACHE`) — Supreme Court circulars & Official Gazette notifications
* **Bidirectional Hindi ↔ English Translator (`services/scrapers/translator.py`):** Automatic Devanagari/Latin script detection, live public GTX translation with LRU caching + offline Indian civic glossary fallback, automatic HI→EN translation on ingest, and `POST /api/v1/scrapers/translate` + `POST /api/v1/scrapers/translate-batch` endpoints caching translations in Postgres.
* **Mission Control UI (`apps/web/src/app/scrapers/page.tsx`) & Navbar Polish:** 7-portal live status cards, one-click **Run Live** triggers, **Feed: English | हिन्दी | Original** switcher synced with global `EN | हिं` toggle, **Live Translate All**, per-card **Translate → EN / हिन्दी में अनुवाद** + **Original** toggles, bilingual CSV export, and Run Telemetry table.
* **Repo Quality:** Added FastAPI-compatible root `ruff.toml`, wired `wave7` into `TIER_1_HOURLY` scheduler, and verified 73/73 unit tests.

## 3. Verified Live Metrics (2026-12-22)

* **Backend Tests (`make test`):** **73 passed, 0 failed** (`1.07s` on Python 3.11.18 / pytest 9.2.0).
* **Lint (`make lint`):** `ruff check apps/api services tests` — **All checks passed (0 errors)**.
* **Frontend Build (`make web-build`):** `tsc --noEmit` + `next build` clean across **14/14 static routes** (`/`, `/money-flow`, `/workforce`, `/scrapers`, `/intelligence`, `/watchlists`, `/tenders`, `/projects`, `/directory`, `/developer`, `/system`).
* **Live Scraper Fleet (`make wave7`):** **6/7 portals live (`200 OK`)** on first run (`PIB`, `RBI`, `CAG`, `PESB`, `CPPP/GeM`, `PRS Bills`), **108 scraped signals** stored & indexed.
* **Phase 5 Search Index (`make phase5`):** **547 total indexed records** (`104` tenders, `50` projects, `95` officials, `51` fiscal flows, `81` workforce, `40` pay/pension, `18` circulars, `108` live scraped signals).

## 4. Known Limitations

1. **Official Gazette / Supreme Court (`gazette_sc_notices`):** `sci.gov.in/notices-circulars/` returned HTTP `404` on the initial run, so the scraper transparently fell back to `FALLBACK_CACHE` (4 statutory notices); URL tuning can switch it to `LIVE_HTTP` once the active SCI/eGazette feed path is verified.
2. **DoPT `whats-new` SPA Shell:** `dopt.gov.in/whats-new` serves a JS-rendered shell; `dopt_pesb_postings` currently pulls live board vacancies and circulars directly from `pesb.gov.in`.

## 5. Next Steps — Phase 10 (Real-Time Alerting & Intelligence Automation)

1. **Wire Watchlists to Live Scraped Signals:** Automatically evaluate Phase 5 Watchlists against newly scraped Phase 9.2 signals (`PIB`, `CAG`, `RBI`, `PESB`, `CPPP/GeM`, `PRS`, `Gazette`) and dispatch HMAC webhooks / email alerts on matches.
2. **Flip `gazette_sc_notices` to `LIVE_HTTP` (7/7 Live):** Point `gazette_sc_notices` to live server-rendered Supreme Court / IndiaCode / eGazette endpoints.
3. **Production Deployment & Live Monitoring:** Deploy `docker-compose.prod.yml` with the `worker` scheduler running `TIER_1_HOURLY` (`wave4` + `wave7` + `phase2` + `phase5`) continuously.