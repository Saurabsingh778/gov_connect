# GovConnect: End-to-End Project Plan & Production Roadmap

## 1. Executive Summary & Vision

**GovConnect** is an interactive public-data intelligence platform that aggregates, normalizes, cross-links, and tracks government tenders, public investment projects, circulars, and publicly disclosed departmental/official directories across fragmented central, state, and PSU portals.

### The Core Problem
Indian public-sector data is published across hundreds of disconnected portals with inconsistent layouts, poor search, no cross-referencing between projects and tenders, and heavy reliance on scanned PDFs. When a tender deadline shifts, an eligibility clause changes, or a project budget is revised via a corrigendum, citizens, contractors, researchers, and journalists must manually hunt through portals and compare PDFs line by line.

### Product Differentiators
1. **Cross-Linked Entity Graph:** Connects each public investment project to its tenders, corrigendums, awarded contractors, issuing department, and designated nodal officers.
2. **Clause-Level Semantic Diffs:** Automatically pairs amendments/corrigendums with their parent notices and displays side-by-side red/green changes for dates, budgets, quantities, and eligibility criteria.
3. **Interactive Geospatial & Spend Explorer:** District- and state-level maps, budget breakdowns, and timeline filters.
4. **Strict Provenance & Verifiability:** Every parsed field links directly back to the original government URL, archived raw PDF, capture timestamp, and exact page number.
5. **Privacy-Safe Public Official Data:** Restricts employee-related datasets strictly to publicly disclosed official directories, sanctioned vs. filled strength, transfer/posting orders, and nodal officer designations—excluding private PII in alignment with India's Digital Personal Data Protection (DPDP) Act, 2023.

---

## 2. System Architecture & Technology Stack

| Layer | Recommended Stack | Responsibility |
| :--- | :--- | :--- |
| **Ingestion & Connectors** | Python, Scrapy/Playwright, HTTPX, Celery + Redis | Modular portal adapters, scheduled delta polling, ETag/hash deduplication, dead-letter queue (DLQ) |
| **Document Intelligence** | Docling / PaddleOCR / Tesseract, PyPDF, Pydantic + LLM extraction | Layout-aware OCR on scanned PDFs, structured JSON extraction, clause segmentation |
| **Diff & Entity Engine** | Python, RapidFuzz, Sentence-Transformers, NetworkX / Postgres graph tables | Corrigendum-to-parent matching, structured + semantic clause diffing, entity resolution |
| **Primary Database** | PostgreSQL 16 + PostGIS + pgvector | Relational entities, geospatial district/coordinate queries, hybrid full-text + vector search |
| **Object Storage** | MinIO (dev/self-hosted) or AWS S3 / Cloudflare R2 (prod) | Immutable archive of raw HTML snapshots, JSON payloads, and original PDFs |
| **Backend API** | FastAPI, SQLAlchemy (async), Alembic, Redis Cache | REST/JSON APIs, geo-filtering, diff endpoints, RAG Q&A service, auth & rate limiting |
| **Interactive Frontend** | Next.js (React + TypeScript), Tailwind CSS, MapLibre GL, TanStack Table | Interactive map explorer, fast filterable grids, visual diff viewer, PDF provenance drawer |
| **DevOps & Monitoring** | Docker, GitHub Actions, Prometheus, Grafana, Sentry | Automated CI/CD, connector health dashboards, error tracking, automated DB backups |

---

## 3. Canonical Data Model

All portal-specific formats normalize into a unified schema so the frontend and search engine stay completely decoupled from individual government websites.

| Table / Entity | Key Fields | Purpose |
| :--- | :--- | :--- |
| `sources` | `source_id`, `portal_name`, `base_url`, `tier`, `polling_cron`, `health_status`, `last_success_at` | Registry and live health tracking for every integrated portal |
| `raw_documents` | `doc_id`, `source_id`, `source_url`, `sha256_hash`, `s3_key`, `mime_type`, `fetched_at`, `extractor_version` | Immutable provenance store and deduplication layer |
| `tenders` | `tender_id`, `official_ref_no`, `title`, `department_id`, `estimated_value_inr`, `bid_open_date`, `bid_close_date`, `status`, `geom` | Normalized public tender records with geospatial coordinates |
| `document_versions` | `version_id`, `parent_entity_id`, `version_num`, `doc_id`, `extracted_json`, `diff_summary_json`, `published_at` | Tracks original notices + every corrigendum/amendment and computed diffs |
| `projects` | `project_id`, `name`, `sector`, `state`, `district`, `sanctioned_budget_inr`, `start_date`, `expected_completion`, `status`, `geom` | Public investment and infrastructure project tracker |
| `departments` | `department_id`, `name`, `ministry_or_state`, `level` (Central/State/PSU/Municipal), `parent_dept_id` | Hierarchical government organization tree |
| `official_directory` | `record_id`, `department_id`, `designation`, `officer_name`, `office_email`, `jurisdiction`, `source_doc_id`, `as_of_date` | Publicly disclosed nodal officers, sanctioned strength, and official directories (no private PII) |
| `entity_links` | `link_id`, `from_type`, `from_id`, `to_type`, `to_id`, `relation_type`, `confidence_score` | Cross-linking graph (e.g., `tender -> funds -> project`, `officer -> oversees -> department`) |
| `watchlists` | `watchlist_id`, `user_id`, `filter_query_json`, `alert_channel`, `frequency`, `last_notified_at` | User subscriptions for automated tender, project, and corrigendum alerts |
| `fiscal_flows` | `flow_id`, `fiscal_year`, `period`, `estimate_type`, `flow_stage`, `category`, `sub_category`, `method`, `state`, `department_id`, `amount_inr`, `share_pct`, `source_doc_id` | Tracks end-to-end public money flow (Earning -> Borrowing -> Allocation -> Expenditure) with When/Where/How dimensions |
| `public_debt_instruments` | `instrument_id`, `fiscal_year`, `lender_or_market`, `instrument_type`, `principal_inr`, `interest_rate_pct`, `maturity_year`, `linked_project_id`, `source_doc_id` | Tracks domestic market loans (G-Secs, T-Bills, NSSF) and external multilateral sovereign loans |
| `disbursement_tranches, `state_fiscal_transfers` (28-State 10-year 14th/15th/16th FC devolution & capex loans)` | `tranche_id`, `fiscal_year`, `scheme_or_program`, `disbursement_method`, `state`, `sanctioned_inr`, `released_inr`, `utilized_inr`, `release_quarter`, `source_doc_id` | Tracks how and when sanctioned funds are released and utilized across DBT/PFMS, SNA, devolution, and procurement |
| `workforce_strength` | `strength_id`, `fiscal_year`, `entity_level`, `ministry_or_state`, `employee_group`, `sanctioned_posts`, `filled_posts`, `vacant_posts`, `vacancy_rate_pct`, `estimated_annual_pay_inr` | Tracks DPDP-compliant sanctioned vs. filled vs. vacant public establishment strength across Central Ministries, States & Group A/B/C |
| `pay_pension_outflows` | `outflow_id`, `fiscal_year`, `category`, `amount_inr`, `share_of_rev_exp_pct`, `linked_fiscal_flow_id` | Links annual Pay & Pension expenditure directly to Phase 7 `fiscal_flows` revenue expenditure |
| `public_posting_circulars` | `circular_id`, `order_ref_no`, `title`, `cadre_or_service`, `officer_name`, `from_designation`, `to_designation`, `order_date`, `source_url` | DPDP-scrubbed public gazette/ACC transfer circulars and PSU board disclosures linked into `entity_links` |
| `scraped_signals` | `signal_id`, `scraper_code`, `signal_type`, `external_id`, `title`, `summary`, `ministry_or_agency`, `state`, `amount_inr`, `severity_or_tag`, `content_hash`, `raw_metadata_json` | Deduplicated live civic intelligence signals across 7 portals with bilingual HI↔EN translations & `entity_links` |
| `scraper_runs` | `run_id`, `scraper_code`, `mode`, `status`, `http_status`, `items_fetched`, `items_new`, `items_updated`, `entity_links_created`, `duration_ms` | Live telemetry and health audit log for every manual or scheduled scraper execution |

---

## 4. Phased Execution Plan (First to Last)

### Phase 0: Foundation, Compliance & Target Portal Audit (Weeks 1–2)
**Objective:** Lock in architecture, legal boundaries, repository structure, and 2–3 high-reliability starter portals.

- [ ] Set up monorepo structure (`apps/web`, `apps/api`, `services/connectors`, `services/doc_intel`, `infra/`).
- [ ] Spin up local dev environment via Docker Compose (PostgreSQL + PostGIS + pgvector, Redis, MinIO).
- [ ] Implement initial Alembic database migrations for the canonical schema.
- [ ] Draft and lock the **Public Data & DPDP Compliance Policy** (strict allow-list of public official fields; explicit PII scrubber blocking personal mobile numbers, Aadhaar/PAN, and residential addresses).
- [ ] Audit and select **3 Phase-1 Starter Sources** (prioritizing open APIs and clean PDF directories before heavy CAPTCHA portals):
  1. Open Government Data (`data.gov.in`) public investment/infrastructure datasets.
  2. One central or state public tender/e-procurement feed with accessible notice PDFs.
  3. One public departmental directory / sanctioned-post dataset.
- [ ] Define JSON extraction schemas (Pydantic models) and golden test fixtures (20–30 real sample PDFs/records for accuracy benchmarking).

**Exit Criteria:** Local stack boots with one command; canonical schema migrated; 3 starter sources audited with sample raw payloads archived.

---

### Phase 1: Core Ingestion & Document Intelligence Pipeline (Weeks 3–5)
**Objective:** Build reliable, idempotent ingestion workers and a high-accuracy PDF-to-JSON extraction pipeline.

- [ ] Build the `BaseConnector` abstract interface (`fetch_index()`, `fetch_detail()`, `normalize()`, `health_check()`).
- [ ] Implement the 3 starter connectors with polite rate-limiting, retries with exponential backoff, and User-Agent identification.
- [ ] Implement SHA-256 content hashing and `ETag`/`Last-Modified` checks so unchanged documents are skipped automatically.
- [ ] Build the raw document archiver writing original PDFs and HTML snapshots to S3/MinIO.
- [ ] Build the Document Intelligence worker:
  - Detect native text vs. scanned PDFs automatically.
  - Run layout-aware OCR (preserving tables and multi-column layouts) on scanned notices.
  - Extract structured fields (ref numbers, currency amounts normalized to INR, dates normalized to ISO-8601, district/state geocoding) with page-level provenance coordinates.
- [ ] Add automated PII scrubbing middleware before persisting extracted text or official directory rows.
- [ ] Benchmark extraction accuracy against the 20–30 golden sample documents (target ≥92% exact field accuracy on dates, amounts, and reference IDs).

**Exit Criteria:** End-to-end automated pipeline ingests, archives, OCRs, and stores structured records from all 3 starter sources with zero duplicate rows on re-runs.

---

### Phase 2: Diff Engine, Entity Graph & Core Backend APIs (Weeks 6–8)
**Objective:** Build the signature intelligence features (corrigendum diffs and cross-linked entities) and expose fast, filterable APIs.

- [ ] Build the **Corrigendum Matcher** linking amendment notices to parent tenders/circulars via official reference numbers, department + title fuzzy matching, and URL lineage.
- [ ] Build the **Structured & Clause-Level Diff Engine**:
  - Field-level diffs (e.g., `bid_close_date`, `estimated_value_inr`, `emd_amount`).
  - Semantic clause-level diffs (detecting added, removed, or modified eligibility/technical clauses in PDFs).
- [ ] Build the **Entity Resolution Pipeline** to normalize department/ministry names, map locations to standardized Indian state/district GeoJSON boundaries, and populate `entity_links`.
- [ ] Build FastAPI endpoints:
  - Paginated search & multi-facet filtering (`/api/v1/tenders`, `/api/v1/projects`, `/api/v1/directory`).
  - Geospatial bounding-box & district aggregation endpoints (`/api/v1/geo/summary`).
  - Version history & diff endpoint (`/api/v1/entities/{id}/diffs`).
  - Source health & freshness endpoint (`/api/v1/system/sources`).
- [ ] Add Redis caching for heavy geo-aggregation and homepage summary queries.
- [ ] Write unit and integration test suites covering API contracts, diff accuracy, and edge cases.

**Exit Criteria:** API responds in <300ms for filtered queries and <500ms for geo-aggregations; corrigendum diffs render cleanly as structured JSON.

---

### Phase 3: Interactive Frontend & Alpha Launch (Weeks 9–11)
**Objective:** Build a fast, intuitive, interactive web interface that turns raw government records into explorable insights.

- [ ] Build the **Global Search & Unified Explorer** with instant faceted filtering (sector, state/district, budget range, status, date window, source portal).
- [ ] Build the **Interactive Geospatial Map Dashboard** (MapLibre GL) displaying state/district choropleths for active tender value, project counts, and drill-down popups.
- [ ] Build the **Visual Diff Viewer** showing side-by-side red/green highlights of changed tender clauses, dates, and budgets across document versions.
- [ ] Build the **Entity Profile Pages** (Project View, Tender View, Department View) displaying linked records via interactive relationship cards.
- [ ] Build the **Provenance & PDF Verification Drawer** so users can click any extracted field to view the original archived PDF page and official source link.
- [ ] Add responsive mobile layout and accessible contrast/keyboard navigation.
- [ ] Deploy to a **Staging Environment** and conduct alpha testing with 10–15 target users (engineers, contractors, researchers).

**Exit Criteria:** Complete user journeys work end-to-end on staging; critical UI/UX bugs from alpha testing resolved.

---

### Phase 4: First Production Release — v1.0 MVP Launch (Weeks 12–13)
**Objective:** Ship a hardened, reliable, publicly accessible **First Production (v1.0)** release.

- [ ] Provision production infrastructure (managed PostgreSQL with PostGIS/pgvector, managed Redis, S3/R2 bucket with versioning, container host for API/workers, CDN for Next.js frontend).
- [ ] Configure HTTPS/TLS, strict CORS, API rate limiting, and WAF/DDoS protection (e.g., Cloudflare).
- [ ] Set up **GitHub Actions CI/CD** pipelines (automated lint, pytest, typecheck, Docker build, staging deploy, manual-gated production deploy).
- [ ] Configure automated daily PostgreSQL backups + point-in-time recovery (PITR) and verify a test restore.
- [ ] Deploy observability stack: Sentry (backend/frontend error tracking), Prometheus/Grafana or cloud metrics (API latency, queue depth, connector failure rates), and uptime alerts.
- [ ] Publish public **Data Sources, Freshness & Disclaimer Page** clearly stating update cadence, provenance links, and non-affiliation with government bodies.
- [ ] Execute v1.0 Go-Live and monitor closely for 72 hours.

**Exit Criteria:** Public v1.0 live with ≥99.5% uptime target, automated daily ingestion running without manual intervention, and verified backup recovery.

---

### Phase 5: Intelligence Layer, Alerts & Scale-Up (Weeks 14–18)
**Objective:** Expand from a searchable portal into an active intelligence and monitoring platform.

- [ ] **Hybrid RAG Natural-Language Q&A:** Index chunked PDF text into `pgvector` and build a citation-enforced Q&A bar (every claim linked to exact document + page; explicit refusal when sources don't contain the answer).
- [ ] **User Accounts & Smart Watchlists:** Let users save custom filters (e.g., *"UP PWD Road Tenders > ₹2 Cr"* or *"Any corrigendum on Tender X"*) and receive real-time or daily digest alerts via Email, Webhook, or Telegram.
- [ ] **Expanded Portal Coverage:** Add 5–10 additional high-value portals (e.g., additional state e-procurement portals, PSU tender feeds, Smart Cities / national infrastructure trackers, public recruitment/transfer circulars).
- [ ] **Analytics & Trend Dashboards:** Department-wise spend trends, average bid-extension frequency, project delay indicators, and sanctioned-vs-filled official strength visualizations.
- [ ] **User Feedback & Data Correction Loop:** Add a *"Report OCR/Data Issue"* button on every entity page feeding an internal moderation/re-extraction queue.

**Exit Criteria:** RAG Q&A passes citation-fidelity audit; alerts deliver reliably within SLA; 8–13 total live portals updating automatically.

---

### Phase 6: Final Production — v2.0 Full Platform & Open Ecosystem (Weeks 19–24)
**Objective:** Mature GovConnect into a resilient, multi-lingual, horizontally scalable **Final Production (v2.0)** platform with an extensible ecosystem.

- [ ] **Public Connector SDK:** Extract the connector framework into a clean, documented plugin SDK so contributors or internal teams can add a new portal via a single isolated adapter package + schema tests.
- [ ] **Public Read-Only Developer API & Open Exports:** Offer API keys, rate-limited JSON/CSV/GeoJSON exports, and OpenAPI documentation for journalists, civic-tech builders, and researchers.
- [ ] **Bilingual / Multi-Language Support:** Add Hindi + English UI localization and support OCR/search across Hindi/regional-language government circulars.
- [ ] **Horizontal Scaling & Performance Tuning:** Separate OCR/ML GPU/CPU worker pools from lightweight HTTP scraper pools, add read replicas for heavy analytical queries, and implement Elasticsearch/OpenSearch only if PostgreSQL full-text + pgvector hits latency limits.
- [ ] **Security & Load Audit:** Run load testing (Locust/k6) simulating 10x traffic spikes, conduct OWASP security review, and finalize disaster-recovery runbooks.

**Exit Criteria:** Production v2.0 handles high concurrent traffic smoothly, supports modular portal onboarding in <1 day per new source, and maintains automated data-quality SLAs.

---

### Phase 7: Public Money Flow Intelligence ("Follow the Rupee") (Weeks 25–28)
**Objective:** Track the complete lifecycle of Indian public money—from **Earning** (Direct/Indirect Taxes, Non-Tax Revenue) and **Borrowing/Loans** (Domestic G-Secs, NSSF, Multilateral External Debt) to **Allocation** and **Spending**—explicitly answering **When**, **Where**, and **How** (disbursement mechanisms) every rupee moves.

- [x] **Canonical Public Finance Schema (`0005_phase7_money_flow`):** Add `fiscal_flows`, `public_debt_instruments`, and `disbursement_tranches` linked to `departments`, `projects`, `raw_documents`, and `entity_links`.
- [x] **Wave 5 Public Finance Connectors (`services/connectors/wave5/`):** Register SDK-compliant adapters for Union Budget *Budget at a Glance* (`FY2024-25 Actuals`, `FY2025-26 RE`, `FY2026-27 BE`), CGA quarterly fiscal burn profiles, RBI public debt/borrowing instruments, and DBT/PFMS/SNA disbursement tranches.
- [x] **Finance Intelligence APIs & Open Exports (`/api/v1/finance/*`):** Expose `/finance/overview`, `/finance/flow-graph` (Earning + Loans → Consolidated Fund → Spending), `/finance/timeline` (When), `/finance/loans`, `/finance/methods` (How), and `/exports/finance` (CSV/JSON).
- [x] **Grounded Q&A & Search Integration:** Index `FISCAL_FLOW` records into `search_chunks` so Hybrid Semantic Search and Citation-Enforced Q&A answer budget, borrowing, and spending questions with verified source citations.
- [x] **Interactive Money Flow Explorer (`/money-flow`):** Build a widescreen, bilingual visual explorer with FY/estimate switching, Earning→Loans→Spending flow breakdown, quarterly burn-rate chart, disbursement method utilization bars, and sovereign debt table.

**Exit Criteria:** Users can trace any fiscal year's Union Rupee end-to-end (Earning → Loans → Spend), inspect quarterly burn rates and disbursement methods, export CSV/JSON, and query fiscal flows in Grounded Q&A.

---

- [x] **Phase 7.2 Deep Ledger Upgrade:** 10-year series (`FY2017-18`–`FY2026-27`), 3-tier `Pool → Ministry/Demand for Grant → Major Head Code` accounting hierarchy with BE/RE/Actual slippage (`0006_phase7_deep_money_flow`), 28-State 14th→15th→16th FC devolution comparisons, interactive SVG Sankey flow graph, and side-by-side multi-year flow comparator (`/api/v1/finance/history`, `/drilldown`, `/compare`, `/states`).

### Phase 8: DPDP-Compliant Public Employee & Workforce Intelligence (Weeks 29–32) — Completed
**Objective:** Expand public accountability into government workforce capacity and establishment expenditure while strictly upholding India's DPDP Act, 2023 (zero private PII).

- [x] **Sanctioned vs. Filled vs. Vacant Strength Analytics (`0007_phase8_public_workforce`):** Ingested Department of Expenditure Pay Research Unit (PRU) and Union Budget *Statement of Strength of Establishment* datasets across Central Ministries, States, and Group A/B/C cadres (`FY2022-23`–`FY2026-27`).
- [x] **Pay, Allowances & Pension Flow Cross-Links:** Linked establishment strength and 10-year Pay & Pension outflows directly to Phase 7 `fiscal_flows` revenue expenditure.
- [x] **Public Civil Lists & Transfer/Posting Tracker:** Built DPDP-scrubbed senior civil lists, PSU board disclosures, `/api/v1/workforce/*` APIs, and the 4-tab `/workforce` explorer with multi-year comparator.

**Exit Criteria:** Interactive Workforce & Establishment Strength explorer live with zero DPDP PII leakage and direct links to ministry budgets.

---

### Phase 9 & 9.2: Autonomous 7-Portal Live Civic Scrapers & Bidirectional HI ↔ EN Translation (Weeks 33–36) — Completed
**Objective:** Differentiate GovConnect with an autonomous, polite, DPDP-safe live scraper fleet that pulls real-time signals across India's executive, monetary, audit, procurement, legislative, and judicial portals with built-in Hindi ↔ English translation.

- [x] **Universal Live Scraper Engine (`0008_phase9_live_scrapers`, `services/scrapers/engine.py`):** Polite HTTP/RSS fetcher with `robots.txt` compliance, `.gov.in`/`.nic.in` intermediate SSL CA fallback, Indian `₹ Crore / Lakh` extraction, state geo-tagging, DPDP PII scrubbing, SHA-256 deduplication, and automatic `entity_links` wiring.
- [x] **7-Portal Live Fleet (`services/scrapers/portals.py`, `make wave7`):**
  1. PIB Press Releases & Cabinet Decisions (`LIVE_RSS`)
  2. RBI Sovereign Debt & Monetary Policy (`LIVE_RSS`)
  3. CAG Performance & Compliance Audits (`LIVE_HTTP`)
  4. DoPT Civil List & PESB PSU Board Postings (`LIVE_HTTP`)
  5. CPPP & GeM Public Procurement Tenders (`LIVE_HTTP`)
  6. PRS Legislative Research & Parliament Bills (`LIVE_HTTP`)
  7. Official Gazette & Supreme Court Notifications (`LIVE_HTTP` / `FALLBACK_CACHE`)
- [x] **Bidirectional Hindi ↔ English Translation (`services/scrapers/translator.py`):** Auto-detects Devanagari vs. Latin script, translates Hindi notices to English on ingest, caches live translations in Postgres via `/api/v1/scrapers/translate` and `/api/v1/scrapers/translate-batch`, and provides an offline Indian civic glossary fallback.
- [x] **Mission Control UI (`/scrapers`):** 7-portal status grid, one-click **Run Live** triggers, **Feed: English | हिन्दी | Original** switcher synced with global `EN | हिं` toggle, per-card live translation buttons, bilingual CSV export, and Run Telemetry ledger.

**Exit Criteria:** Live scraper fleet wired into `TIER_1_HOURLY` scheduler and Phase 5 Q&A search index with 73/73 passing unit tests, 0 Ruff lint errors, and clean Next.js 15 production build.

---

### Phase 9.3 & 9.4: UI Cross-Wiring, API Security Hardening & Centralized Data Provenance — Completed
- [x] **UI & Cross-Wiring Upgrade (Phase 9.3):** Homepage `LiveCivicPulse`, unified 36-State drill-down (`/states/[state]` + slide-over drawer), `SignalDetailDrawer`, and automatic Wave 7 → Phase 5 Watchlist alert evaluation with live Navbar unread counter.
- [x] **Security, Rate-Limit Hardening & Provenance Guard (Phase 9.4):** Scoped `X-API-Key` enforcement (`admin:keys`, `write:watchlists`, `write:webhooks`, `write:scrapers`, `read:exports`), spoof-resistant `X-Forwarded-For` / forged-key rate-limit fixes, centralized `OFFICIAL`/`ESTIMATE`/`SAMPLE` provenance tagging, and strict `APP_ENV=production` sample blocking.

---

### Phase 10: High-Moat Scattered Government Data & Deep Cross-Wiring (In Progress)
**Objective:** Connect India's highest-value scattered official disclosures (unindexed PDFs, legacy HTML iframes, ministry circulars, and tribunal orders—100% DPDP Act 2023 compliant) directly into GovConnect's State Intelligence, Entity Graph (`entity_links`), Money Flow, Workforce, and Watchlist Alerting layers.

#### Phase 10.1: Parliamentary Q&A PDF Scraper (`sansad.in`) + Live CGA Monthly Accounts (`cga.nic.in`) — Completed (2026-12-22)
- [x] **Parliamentary Q&A PDF Scraper (`sansad_parliament_qa`):** Pools 400 recent 18th Lok Sabha questions (`sansad.in/api_ls/question/qetFilteredQuestionsAns`) across the full weekly ministry rotation + Rajya Sabha Government Assurances, parses Ministry-signed PDFs & multi-row annexure tables, and dynamically upgrades `workforce_strength` (`ESTIMATE` → `OFFICIAL`, verified live: **9 rows upgraded**).
- [x] **Live CGA Monthly Accounts (`cga_monthly_accounts`):** Follows `cga.nic.in` `/writereaddata/MonthAccount/.../DATA*.htm` iframes for YTD Union Receipts, Capex Burn, Fiscal Deficit, Interest Payments & Provisional Accounts, dynamically upgrading `fiscal_flows` (`ESTIMATE` → `OFFICIAL`, verified live: **28 CGA rows upserted, 28 annual flows upgraded**).
- [x] **Phase 5 RAG & UI Integration:** Incremental `search_chunks` indexing + RAG Q&A citations, `GET /api/v1/finance/cga-actuals`, Live CGA strip on `/money-flow`, per-row `OFFICIAL` badges on `/workforce`, and 9-portal controls on `/scrapers`, `LiveCivicPulse`, and `StateIntelligenceView` (**104/104** pytest, **0** lint errors, clean 14-route Next.js build, zero DB migrations).

#### Phase 10.2: Contractor Award & Debarment Intelligence ("Follow the Contractor") — Planned (Next · Effort: Medium)
- [ ] **Schema Migration (`0009_phase10_contractors`):** Add `contractors`, `contract_awards`, and `debarment_orders` tables with normalized legal entity resolution (CIN/GSTIN/PAN-redacted institutional identifiers only—DPDP compliant).
- [ ] **Multi-Portal AOC & Banning Scrapers:** Scrape `eprocure.gov.in` Award of Contract (AOC) notices & Debarred Bidders, GeM suspended sellers, and NHAI / Indian Railways banning circulars.
- [ ] **Cross-Wiring & Red-Flag Alerts:** Link `Tender ↔ Winning Contractor ↔ Debarment Order ↔ CAG Audit Red-Flag` in `entity_links`, compute repeat-winner concentration metrics, trigger instant Watchlist red-flag alerts, and ship `/api/v1/contractors/*` + `/contractors` explorer UI.

#### Phase 10.3: District Drill-Down & Environmental/Land Clearance Bottlenecks — Planned (Effort: High)
- [ ] **District & Constituency Ground Truth:** Ingest `omms.nic.in` (PMGSY rural roads lengths/costs), `mplads.gov.in` (sanctioned vs. completed local works), and `egramswaraj.gov.in` (Panchayat allocations) to extend the 36-State map down to **780+ Districts** on `/states/[state]`.
- [ ] **PARIVESH & Land Acquisition Gazette:** Scrape `parivesh.nic.in` (MoEFCC EC/FC/CRZ clearance stages & forest land diverted) and `egazette.gov.in` (NHAI Section 3A/3D land acquisition notices) and cross-wire `Clearance Stage → Land Gazette → CPPP Tender → Capex Project`.

#### Phase 10.4: RBI Weekly SDL & G-Sec Borrowing Yields — Planned (Effort: Low–Med)
- [ ] **State Sovereign Borrowing Telemetry:** Scrape `rbi.org.in` weekly State Development Loan (SDL) & G-Sec auction results to track state-by-state cut-off yields and spreads over 10Y G-Sec directly inside `/money-flow` and `/states/[state]`.

#### Phase 10.5: Regulatory & Tribunal Orders — Planned (Effort: Medium)
- [ ] **Cartel, Stay & Tariff Scrapers:** Ingest `cci.gov.in` (bid-rigging/cartel orders), `greentribunal.gov.in` (NGT environmental project stays), and `cercind.gov.in` (power tariff rulings).
- [ ] **Cross-Wiring:** Link CCI cartel orders → Tenders/Contractors and NGT stay orders → Projects/PARIVESH clearances.

#### Phase 10.6: 9/9 Live Portal Parity & Production Ops — Planned (Effort: Low–Med)
- [ ] **9/9 Live Portal Parity:** Update `gazette_sc_notices` to live server-rendered SCI / eGazette / IndiaCode endpoints so all 9+ portals run `LIVE_HTTP`/`LIVE_RSS`.
- [ ] **Production Always-On Deployment:** Deploy `docker-compose.prod.yml` with `APP_ENV=production`, `ADMIN_API_KEY`, official `WAVE4_FEED_FILE`, continuous `TIER_1_HOURLY` scheduler, and HMAC webhook delivery monitoring.

---

## 5. First Production (v1.0) vs. Final Production (v2.0) Comparison

| Dimension | First Production (v1.0 MVP) | Final Production (v2.0 Full Platform) |
| :--- | :--- | :--- |
| **Data Coverage** | 3 reliable starter portals (1 OGD dataset, 1 tender portal, 1 directory) | 15+ central, state, PSU, and municipal portals via modular Connector SDK |
| **Core Features** | Search, filters, interactive map, visual diff viewer, PDF provenance | Full entity graph, citation-verified RAG Q&A, custom alerts, analytics dashboards |
| **Language Support** | English UI + English/basic Hindi OCR | Bilingual UI (English + Hindi) + multi-script circular OCR & search |
| **Infrastructure** | Single-region managed DB + Redis + container app + S3 | Auto-scaling API & dedicated OCR worker pools, DB read replicas, CDN caching |
| **External Access** | Web UI only | Web UI + Public Developer API + CSV/GeoJSON bulk exports |
| **Reliability Target** | Automated daily sync, basic health alerts, 99.5% uptime | Tiered real-time/hourly sync, canary drift detection, auto-backfill, 99.9% uptime |

---

## 6. Post-Production Updation & Maintenance Methods

A government-data platform succeeds or fails on **freshness and accuracy after launch**. Use five structured updation mechanisms:

### 1. Tiered Automated Data Updation (Delta Polling)
Do not poll every portal on the same schedule. Assign each source to a refresh tier:

| Tier | Data Type | Refresh Cadence | Updation Mechanism |
| :--- | :--- | :--- | :--- |
| **Tier 1 (High Velocity)** | Active tenders, corrigendums, bid extensions | Every 1–4 hours | Incremental listing scan + ETag/Last-Modified + SHA-256 hash diffing |
| **Tier 2 (Medium Velocity)** | Public investment project milestones, policy circulars | Daily (off-peak IST) | Scheduled batch sync + version comparison against previous snapshot |
| **Tier 3 (Low Velocity)** | Official directories, sanctioned strength, annual budgets | Weekly / Monthly | Full snapshot diffing to detect transfers, new postings, or closed offices |

### 2. Connector Health Monitoring & Schema-Drift Handling
Government websites change HTML structures, rotate SSL certificates, or introduce CAPTCHAs without notice.
- **Automated Canary Tests:** Every connector runs a lightweight schema assertion on fetched payloads. If required fields drop below a 95% fill rate or HTTP 403/5xx errors spike, the connector automatically pauses and fires an alert (Slack/Email/PagerDuty) instead of writing corrupted records.
- **Dead-Letter Queue (DLQ):** Any PDF or HTML page that fails OCR or validation is routed to a DLQ with its raw S3 snapshot preserved so engineers can fix the parser and replay the queue without re-scraping the government portal.
- **Last-Known-Good Fallback:** Never delete live records when a scrape fails; retain the last verified state and surface a subtle *"Last verified: &lt;timestamp&gt;"* badge in the UI.

### 3. Versioned Re-Processing & Model Backfills
OCR engines and LLM extraction prompts improve rapidly.
- Tag every processed record with `extractor_version` (e.g., `ocr_v1.2_prompt_v3`).
- When you upgrade extraction logic, run a **background backfill job** against archived raw PDFs in S3/MinIO filtered by `extractor_version < latest`, comparing new vs. old outputs in shadow mode before promoting updates live.

### 4. Zero-Downtime Application & Database Updation (CI/CD)
- **Code Releases:** Use rolling or blue-green deployments via GitHub Actions with automated smoke tests and instant rollback on elevated 5xx rates.
- **Database Migrations (Expand-and-Contract Pattern):**
  1. *Expand:* Add new columns/tables as nullable without removing old ones.
  2. *Migrate:* Deploy new code writing to both old and new fields and backfill historical rows.
  3. *Contract:* Drop deprecated columns in a later release once zero traffic depends on them.
- **Feature Flags:** Gate newly onboarded state portals or experimental AI features behind feature flags so a noisy new connector can be toggled off instantly without a code deploy.

### 5. Human-in-the-Loop Data Correction Workflow
- Every record page includes a **"Flag Inaccuracy"** action (e.g., wrong budget unit, misparsed date, broken source link).
- Flagged items enter an admin review queue showing the extracted JSON alongside the archived PDF page.
- Approved fixes update the canonical record, log an audit trail, and are automatically added to your golden regression test suite so the same parsing mistake never recurs.

---

## 7. Key Risks & Mitigation Strategy

| Risk | Impact | Mitigation |
| :--- | :--- | :--- |
| **Portal CAPTCHAs & IP Blocking** | Ingestion stalls on target portals | Prioritize official `data.gov.in` APIs, RSS/XML feeds, and open PDF directories first; enforce strict crawl rate limits and transparent caching; never attempt unauthorized bypasses. |
| **OCR / LLM Misreads on Critical Numbers** | Misleading tender values or deadlines erode trust | Enforce strict Pydantic type/range validation, cross-check figures written in both words and digits (e.g., *"Rs. 50 Lakh"* vs. `50,00,000`), and always surface one-click PDF page provenance. |
| **DPDP Act / Privacy Exposure in Employee Data** | Legal and compliance liability | Restrict ingestion strictly to official public directories/sanctioned posts; run automated regex + NER PII scrubbers prior to DB writes; publish a fast takedown/correction request channel. |
| **OCR & LLM Cost Spikes at Scale** | Unsustainable monthly cloud bills | Hash-deduplicate before processing; extract native PDF text directly (zero OCR/LLM cost) whenever possible; use open-weights local OCR (PaddleOCR/Docling) and reserve LLM calls only for complex unstructured clauses. |
| **Duplicate / Fragmented Entities Across Portals** | Broken cross-linking in the entity graph | Maintain a canonical master lookup for ministries, states, and districts (LGD — Local Government Directory codes) and store confidence scores on every automated entity link. |
