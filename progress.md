# GovConnect — Engineering Progress Tracker

**Last Updated:** 2026-12-25

**Repository:** `https://github.com/Saurabsingh778/gov_connect.git`

**Current Milestone:** Phase 10.4b (Official Proof & Document Evidence Harvester — `proof_documents`, Migration `0012`, Magic-Byte Verified PDF/XLSX/CSV Archival across all 15 Portals, Proof Vault & Inline PDF Viewer) Completed & Live Verified (161/161 pytest, 0 ruff errors, 16/16 Next.js routes, 178 verified proofs / 232.2 MB archived)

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
| **Phase 10.1** | Parliamentary Q&A PDF Scraper (`sansad.in/ls`, `sansad.in/rs`) + Live CGA Monthly Accounts (`cga.nic.in`), Dynamic `ESTIMATE → OFFICIAL` Upgrades, Phase 5 RAG Q&A Citations & UI Integration | **Completed (Live Verified)** | **104/104** pytest (`1.74s`), `make lint` (**0 errors**), `make web-build` clean; live `sansad_parliament_qa` (**9 workforce rows upgraded**) & `cga_monthly_accounts` (**28 CGA rows upserted, 28 annual flows upgraded**) |
| **Phase 10.2** | Contractor Award & Debarment Graph (`eprocure.gov.in` AOC & GeM DataTables Debarment API) + `/contractors` Explorer | **Completed (Live Verified)** | Migration `0009_phase10_contractors`; `cppp_award_of_contract` & `debarment_watchlists` **`LIVE_HTTP` `200 OK` (`OFFICIAL`)** (`20` debarments, `74` entity links); **127/127** pytest, `next build` clean (15/15 routes) |
| **Phase 10.3** | District Drill-Down (`egramswaraj.gov.in`) + MoEFCC Clearances (`environmentclearance.nic.in`) + NHAI 3A/3D Land Gazettes (`egazette.gov.in`) | **Completed (Live Verified)** | Migration `0010_phase10_3_districts`; **3/3 portals `LIVE_HTTP` `200 OK` (`OFFICIAL`)** (`district_works: 25`, `clearances: 24`, `land_gazettes: 1`, `signals: 282`); **146/146** pytest (`1.56s`), `ruff` **0 errors**, **16/16** Next.js routes |
| **Phase 10.4** | Live RBI Weekly SDL & G-Sec Borrowing Yields (`rbi.org.in` weekly SDL & G-Sec auctions) | **Completed (Live Verified)** | Migration `0011_phase10_4_rbi_yields`; `rbi_sdl_gsec_yields` **`LIVE_HTTP` `200 OK` (`OFFICIAL`)** (`30` auctions upserted, `30` live `public_debt_instruments` upgraded, `166` entity links, `35` yields indexed); **155/155** pytest (`1.80s`), `ruff` **0 errors**, **16/16** Next.js routes |
| **Phase 10.4b** | Official Proof & Document Evidence Harvester (`proof_documents`, all 15 portals, Proof Vault & inline PDF viewer) | **Completed (Live Verified)** | Migration `0012_phase10_4b_proof_documents`; **178** verified official proofs (**176** PDF, **2** XLSX, **232.2 MB** archived, **5,173** DPDP PII redactions, **178** `HAS_OFFICIAL_PROOF` links & `PROOF_DOCUMENT` chunks); **161/161** pytest (`1.72s`), `ruff` **0 errors**, **16/16** Next.js routes |
| **Phase 10.5** | Regulatory & Tribunal Orders (`cci.gov.in` bid-rigging orders, `greentribunal.gov.in` NGT stays, `cercind.gov.in` tariff rulings) | **Planned (Next)** | CCI cartel orders → Contractors/Tenders & NGT stays → Projects/Clearances |
| **Phase 10.6** | Full 15/15 Live Portal Parity (`gazette_sc_notices` live feed) & Production Deployment Ops | **Planned** | `docker-compose.prod.yml` with `APP_ENV=production`, `ADMIN_API_KEY`, `TIER_1_HOURLY` scheduler & HMAC webhook monitoring |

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
  * Removed `datetime.now(timezone.utc)` stamping from all scraper fallback generators (`published_at=None`).

### Phase 10.1: Parliamentary Q&A PDF Scraper (`sansad.in`) + Live CGA Monthly Accounts (`cga.nic.in`)
* **Parliamentary Q&A Scraper (`services/scrapers/parliament_qa.py`, `sansad_parliament_qa`):** Pools 4 pages (`400` recent 18th Lok Sabha questions covering the full weekly ministry rotation) from `sansad.in/api_ls/question/qetFilteredQuestionsAns` plus Rajya Sabha Government Assurances, prioritizes core workforce/vacancy ministries (`Railways`, `Home Affairs`, `Defence`, `DoPT`, `Finance`, `Communications`, `Health`, `Education`), downloads Ministry-signed PDFs (`pdfplumber` + multi-row annexure header parsing), DPDP-scrubs content, and upgrades matching `workforce_strength` rows (`ESTIMATE` → `OFFICIAL`, **9 rows upgraded live**) strictly from live non-fallback runs.
* **Live CGA Monthly Accounts Scraper (`services/scrapers/cga_accounts.py`, `cga_monthly_accounts`):** Scrapes Controller General of Accounts (`cga.nic.in/MonthlyReport/Published/{month}/{fy}.aspx`), automatically follows embedded `/writereaddata/MonthAccount/.../DATA*.htm` iframes, parses serial-numbered *Union Government Accounts at a Glance* tables & Provisional Accounts, and upgrades `fiscal_flows` (**28 CGA rows upserted & 28 annual flows upgraded live**) from `ESTIMATE` to `OFFICIAL` strictly from live non-fallback runs.
* **API & Frontend Updates:** Added `GET /api/v1/finance/cga-actuals`, dynamic `data_provenance` & `cga_actuals` on `/api/v1/finance/overview`, `official_disclosures_count` on `/api/v1/workforce/overview`, Live CGA Monthly Actuals strip on `/money-flow`, and `make phase10-1`.

### Phase 10.2: Contractor Award & Debarment Intelligence ("Follow the Contractor")
* **Migration:** `0009_phase10_contractors` — added `contractors`, `contract_awards`, and `debarment_orders`.
* **Live Scrapers (`services/scrapers/contractors.py`, `PoliteLiveScraper.post_form()`):**
  * `cppp_award_of_contract`: live `eprocure.gov.in/epublish/app?page=ResultOfTenders&service=page` parser (`LIVE_HTTP` `200 OK`, `OFFICIAL`).
  * `debarment_watchlists`: live GeM DataTables JSON API (`POST https://gem.gov.in/defaulter/get_seller_data`) for `Buyer_Specific_Debarment` & `Overall_GeMSuspension` (`LIVE_HTTP` `200 OK`, `OFFICIAL`, 20 new contractors/debarments, 74 `entity_links`).
* **Risk Scoring, Concentration & UI:** Implemented multi-factor contractor risk scoring (active debarment, awarded-while-debarred, single-bid flags, CAG red-flags), agency HHI concentration analytics, Watchlist red-flag filters, Phase 5 RAG Q&A citations, `/api/v1/contractors/*`, `/api/v1/exports/contractors`, `/contractors` explorer UI, and `make phase10-2`.

### Phase 10.3: District Drill-Down, Environmental Clearances & NHAI Land Gazettes
* **Migration:** `0010_phase10_3_districts` — added `district_works`, `environmental_clearances`, and `land_gazette_notices`.
* **Live Scrapers (`services/scrapers/districts_clearances.py`, 14-portal `SCRAPER_REGISTRY`):**
  * `district_works_portals`: live eGramSwaraj JSON feed (`https://egramswaraj.gov.in/ongoingActivityStateReport.do?year=2026-2027`) with `parse_egramswaraj_json_items()` (`LIVE_HTTP` `200 OK`, `OFFICIAL`, `20` items in `1,273 ms`).
  * `parivesh_clearances`: live MoEFCC EC transfer disclosures (`https://environmentclearance.nic.in/report/transferofecvesting1.aspx`) with exact 9-column extraction (`LIVE_HTTP` `200 OK`, `OFFICIAL`, `20` items in `1,438 ms`).
  * `nhai_land_gazettes`: live `https://egazette.gov.in/` parser (`LIVE_HTTP` `200 OK`, `OFFICIAL`, `917 ms`) extracting highway codes (`NH-44`, `NE-4`, etc.), Section 3A/3D/RFCTLARR stage, villages, and hectares.
* **Bottleneck Pipeline, Cross-Wiring & UI:** Added `compute_clearance_stall_status()`, `compute_bottleneck_pipeline()` (`Clearance → Land Gazette 3A/3D → Tender → Capex Project`), `crosswire_districts_clearances_from_signals()`, Phase 5 search indexing & RAG Q&A citations, Watchlist `district` & `stalled_clearances_only` filters, `/api/v1/districts/*`, `/api/v1/clearances/*`, `/clearances` explorer page, `StateDistrictDrilldown.tsx` embedded on `/states/[state]`, and `make phase10-3`.

### Phase 10.4: Live RBI Weekly SDL & G-Sec Borrowing Yields
* **Migration:** `0011_phase10_4_rbi_yields` — added `sovereign_yield_auctions` storing state-wise SDL/SGS and Central G-Sec cut-off yields, weighted average yields, 10Y G-Sec benchmark spreads (bps), notified/accepted volumes, and bid-cover ratios.
* **Live Scraper & Cross-Wiring (`services/scrapers/rbi_yields.py`, 15th portal `rbi_sdl_gsec_yields`):** Discovers RBI weekly auction releases via RBI's dedicated *Banker and Debt Manager to Government* index (`https://www.rbi.org.in/scripts/FS_PressRelease.aspx?fn=2757`, with `m.rbi.org.in` and RSS fallback), parses nested ASP.NET HTML tables with `BeautifulSoup` across *Result of Yield/Price Based Auction of State Government Securities* (`rowspan` continuation rows, `price/yield` slash cells, `<sup>` footnotes) and *Government Stock - Auction Results: Cut-off* (`colspan` multi-column labels), normalizes RBI state names (`UTTARPRADESH` → `Uttar Pradesh`, `HIMACHAL PR` → `Himachal Pradesh`, etc.), computes live 10Y G-Sec benchmark spreads (`spread_over_gsec_bps`), upserts `sovereign_yield_auctions` (**30/30 live auctions**) and live `OFFICIAL` `public_debt_instruments` (**30 upgraded**), and creates `entity_links` (**166 total**, **84 cross-wired**) to `GEO_REGION`, `PUBLIC_DEBT_INSTRUMENT`, and `STATE_FISCAL_TRANSFER`.
* **API, Search, Watchlists & UI:** Added `GET /api/v1/finance/borrowing-yields`, `GET /api/v1/exports/borrowing-yields`, `borrowing_yields` on `GET /api/v1/geo/states/{state_name}/intelligence`, `SOVEREIGN_YIELD` search indexing in Phase 5, `min_spread_bps` watchlist alert filter, Tab 5 (**RBI Borrowing Yields**) on `/money-flow`, State SDL borrowing card on `/states/[state]`, and `make phase10-4`.

### Phase 10.4b: Official Proof & Document Evidence Harvester (`proof_documents`)
* **Migration & ORM Model:** `0012_phase10_4b_proof_documents` — added `proof_documents` (`ProofDocument`) linked to `scraped_signals` and `raw_documents`, storing verified PDF/CSV/TXT/XLSX/DOCX/XML/JSON proof URLs, SHA-256 hashes, byte sizes, page/row counts, DPDP-scrubbed text previews, extracted INR amounts, and verification status (`VERIFIED_ARCHIVED`, `DISCOVERED_ONLY`, `FETCH_FAILED`, `SKIPPED_TOO_LARGE`).
* **Proof Harvester Engine (`services/scrapers/proof_harvester.py`):** Works across all 15 implemented scrapers — discovers proof attachments from signal metadata, direct document URLs, `<a href>`, `<iframe>`/`<embed>`/`<object>`, and ASP.NET `onclick` JS handlers; validates real magic bytes (rejecting fake HTML 404/login pages disguised as `.pdf`/`.csv`); extracts & DPDP-scrubs content (`pdfplumber`/`pypdf`, `csv`, `openpyxl` with pure-stdlib `zipfile`+XML XLSX fallback, `zipfile` DOCX, UTF-8 TXT/XML/JSON); archives into `raw_documents` + `data/raw/...`; wires `HAS_OFFICIAL_PROOF` edges in `entity_links`; upgrades `scraped_signals.source_doc_id` to the primary official proof; and indexes verified proofs into Phase 5 `search_chunks` (`PROOF_DOCUMENT`).
* **API, CLI & Frontend UI:** Added `GET /api/v1/scrapers/proofs`, `GET /api/v1/scrapers/proofs/summary`, `POST /api/v1/scrapers/proofs/harvest`, `?harvest_proofs=true` on `POST /api/v1/scrapers/run`, CLI `harvest-proofs` (`make harvest-proofs` / `make phase10-4b`), **Official Proof Documents** panel with inline `DocumentViewerModal` inspection in `SignalDetailDrawer.tsx`, the **Proof Vault** tab on `/scrapers`, and scoped `Content-Security-Policy: frame-ancestors 'self' <cors_origins>` on `/api/v1/documents/.../raw` in `ObservabilityMiddleware` (preserving `X-Frame-Options: DENY` on all other routes) so verified PDFs render cleanly inline.

## 3. Verified Live Metrics (2026-12-25)

* **Backend Tests (`make test`):** **161 passed, 0 failed** (`1.72s` on Python 3.11.18 / pytest 9.2.0) — covering Phases 0–10.4b including `test_phase10_1_parliament_cga.py`, `test_phase10_2_contractors.py`, `test_phase10_3_districts_clearances.py`, `test_phase10_4_rbi_yields.py`, and `test_phase10_4b_proof_harvester.py`.
* **Lint (`make lint`):** `ruff check apps/api services tests` — **All checks passed (0 errors)**.
* **Frontend Build (`make web-build`):** `tsc --noEmit` + `next build` clean across all **16 routes** (including `/contractors`, `/clearances`, `/money-flow`, `/workforce`, `/scrapers`, `/states/[state]`).
* **Phase 10.4b Live Verification (`make harvest-proofs` & `GET /api/v1/scrapers/proofs/summary`):**
  * **Proof Vault Totals (first 140 of 370 signals scanned):** `signals_with_verified_proof: 101` (`27.3%` overall coverage), `verified_proofs: 178` (**176 PDF**, **2 XLSX**), `failed_proofs: 14`, `total_bytes_archived: 232,175,830` (**232.2 MB**), `total_pii_redactions: 5,173`, `entity_links_created: 178`, `proofs_indexed: 178`.
  * **Top Portal Proof Coverage:** `cppp_gem_tenders` (`9/9`, **100.0%**, 25 PDF), `prs_parliament_bills` (`20/21`, **95.2%**, 38 PDF), `rbi_press_releases` (`16/26`, **61.5%**, 37 PDF + 2 XLSX), `sansad_parliament_qa` (`42/78`, **53.8%**, 42 PDF), `cag_audit_reports` (`10/27`, **37.0%**, 26 PDF), `rbi_sdl_gsec_yields` (`4/35`, **11.4%**, 8 PDF).
* **Phase 10.4 Live Verification (`make phase10-4`):**
  * **`rbi_sdl_gsec_yields`:** `LIVE_HTTP` `200 OK` (`OFFICIAL`) — **30 live items** (`5,373 ms`, `error_message: null`), `auctions_upserted: 30`, `debt_instruments_upserted: 30`, `entity_links_created: 166` (`84` cross-wired), `sovereign_yields_indexed: 35`.
* **Phase 10.3 Live Verification (`make phase10-3`):**
  * **`district_works_portals`:** `LIVE_HTTP` `200 OK` (`OFFICIAL`) — **20 live items** (`1,273 ms`, `error_message: null`), `district_works_indexed: 25`.
  * **`parivesh_clearances`:** `LIVE_HTTP` `200 OK` (`OFFICIAL`) — **20 live items** (`1,438 ms`, `error_message: null`), `clearances_indexed: 24`.
  * **`nhai_land_gazettes`:** `LIVE_HTTP` `200 OK` (`OFFICIAL`) — **1 live item** (`917 ms`, `error_message: null`), `land_gazettes_indexed: 1`.
* **Phase 5 Search Index (`make phase5`):** `tenders: 104`, `projects: 50`, `officials: 95`, `fiscal_flows: 51`, `workforce: 81`, `pay_pension: 40`, `circulars: 18`, `signals: 317`, `contractors: 29`, `contract_awards: 10`, `debarments: 23`, `district_works: 25`, `clearances: 24`, `land_gazettes: 1`, `sovereign_yields: 35`.
* **Live Scraper Fleet (`make wave7`):** **14/15 portals verified live (`LIVE_RSS` / `LIVE_HTTP` `200 OK` / `OFFICIAL`)** (`PIB`, `RBI Press Releases`, `CAG`, `PESB`, `CPPP/GeM`, `PRS Bills`, `Parliament Q&A`, `CGA Monthly Accounts`, `CPPP Awards`, `GeM Debarments`, `eGramSwaraj District Works`, `MoEFCC Clearances`, `NHAI Land Gazettes`, `RBI Weekly SDL & G-Sec Borrowing Yields`).

## 4. Known Limitations

1. **Official Gazette / Supreme Court (`gazette_sc_notices`):** `sci.gov.in/notices-circulars/` returned HTTP `404`; in production it records `LIVE_FAILED` (0 sample rows) until the active SCI/eGazette feed path is updated in Phase 10.6.
2. **Legacy District Portals (`omms.nic.in`, `mplads.gov.in`, `pmgsy.nic.in`):** Currently unreachable from local probes (DNS `Errno -5` / `ConnectTimeout`); `district_works_portals` therefore uses the verified live `egramswaraj.gov.in` JSON endpoint as its primary feed.
3. **DoPT `whats-new` SPA Shell:** `dopt.gov.in/whats-new` serves a JS-rendered shell; `dopt_pesb_postings` pulls live board vacancies and circulars directly from `pesb.gov.in`.
4. **Partial Baseline Estimates:** While Phase 10.1 dynamically upgrades active FY `fiscal_flows` (via live CGA actuals) and matching `workforce_strength` rows (via live Parliamentary Q&A PDFs) to `OFFICIAL`, historical 10-year Union Budget sub-heads and states/ministries without recent parliamentary vacancy replies remain transparently badged `ESTIMATE`.

## 5. Next Steps — Pending Phases (Phase 10.5–10.6 Roadmap)

1. **Phase 10.5 — Regulatory & Tribunal Orders [Next · Effort: Medium]:**
   * **Portals:** `cci.gov.in` (Competition Commission bid-rigging/cartel orders), `greentribunal.gov.in` (NGT environmental stay orders), `cercind.gov.in` (power tariff rulings).
   * **Deliverables:** Cross-wire CCI cartel penalties into Tenders/Contractors and NGT stay orders into Projects/Clearances.
2. **Phase 10.6 — Full 15/15 Live Portal Parity & Production Ops [Effort: Low–Med]:**
   * Flip `gazette_sc_notices` to `LIVE_HTTP` (15/15 live), wire official Wave 4 state OCDS feeds (`WAVE4_FEED_FILE`), and deploy `docker-compose.prod.yml` with `APP_ENV=production`, `ADMIN_API_KEY`, `TIER_1_HOURLY` scheduler, and HMAC webhook delivery monitoring.
