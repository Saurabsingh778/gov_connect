# GovConnect — Engineering Progress Tracker

**Last Updated:** 2026-12-21

**Repository:** `https://github.com/Saurabsingh778/gov_connect.git`

**Current Milestone:** Phase 7 (Public Money Flow Intelligence — Earning → Loans → Allocation → Spend) Implemented — Ready for Phase 8 (Public Employee & Workforce Strength Data)

## 1. Phase Roadmap Overview

| Phase | Scope | Status | Key Verification | 
| ----- | ----- | ----- | ----- | 
| **Phase 0** | Foundation, Docker stack (PostGIS + pgvector, Redis, MinIO), canonical schema, DPDP policy, golden fixtures | **Completed** | Alembic migrations applied; golden schema & PII tests passing | 
| **Phase 1** | Core Ingestion (Waves 1–3) & Document Intelligence (PDF extraction, Indian date/currency parsing, DPDP scrubbing) | **Completed** | 17/17 unit tests; 803 rows ingested across 9 tables; idempotent re-runs | 
| **Phase 2** | Corrigendum Matcher, Structured/Clause Diff Engine, Entity Graph (`entity_links`), FastAPI v1 & Redis Cache + State Backfill | **Completed** | 29/29 unit tests; 361 `entity_links` (35 project states backfilled across 18 states, 39 `project_geo_links`, 1 `tender_project_link`); live `/api/v1/*` verified | 
| **Phase 3** | Interactive Next.js 15 Frontend (Widescreen Dashboard, 36-State Log-Scaled India Map, Tender/Project/Directory Explorers, Diff Viewer) | **Completed** | `tsc --noEmit` + `next build` (8/8 static routes, 0 errors); live UI verified against FastAPI v1 | 
| **Phase 4** | v1.0 MVP Production Hardening (Dockerfiles, `docker-compose.prod.yml`, GitHub Actions CI, API rate-limiting, `/ready` probe, DB backups) | **Completed** | **32/32** pytest (`0.64s`), `make web-build` clean, `make prod-build` (2/2 images built) | 
| **Phase 5** | Intelligence Layer, Hybrid Semantic Search, Citation-Enforced Q&A, Smart Watchlists & Alerts, Sector/State Analytics, Issue Reporting & In-App CSV/PDF Viewer | **Completed** | **43/43** pytest (`1.26s`); migration `0003` applied; **221** `search_chunks` indexed (`make phase5`); **10/10** Next.js static routes (`make web-build`); live CSV/PDF modal verified | 
| **Phase 6** | v2.0 Full Platform & Open Ecosystem (Connector SDK, Wave 4 Multi-State + Corrigenda, Scoped API Keys, CSV/GeoJSON Exports, HMAC Webhooks, Tiered Scheduler & EN/Hindi UI) | **Completed** | **53/53** pytest (`1.55s`); **11/11** Next.js routes; live `/api/v1/developer/*` & Wave 4 corrigenda verified |
| **Phase 7** | Public Money Flow Intelligence (Union Budget Earning → Loans → Allocation → Spend, Quarterly CGA Burn, RBI/Multilateral Debt, DBT/PFMS Tranches & `/money-flow` UI) | **Completed** | Migration `0005` added; Wave 5 SDK connector (`FY2024-25`–`FY2026-27`); `/api/v1/finance/*`, Q&A indexing & `/money-flow` UI |
| **Phase 7.2** | Deep 10-Year Money Flow (`FY17–FY27`), 3-Tier Major Head Drill-Down, Interactive Multi-Year Comparator & 28-State FC Devolution | Implemented (`0006_phase7_deep_money_flow`) |
| **Phase 8** | DPDP-Compliant Public Employee & Workforce Strength Intelligence (Sanctioned vs. Filled Strength, Pay/Pension Flow Links, Civil Lists) | **Next** | — | 

## 2. Completed Work Breakdown

### Phase 0: Foundation & Compliance

* Monorepo layout (`apps/api`, `apps/web`, `services/connectors`, `services/doc_intel`, `services/diff_engine`, `services/intelligence`, `infra`, `docs`, `tests`).

* Local stack via `docker-compose.yml`: PostgreSQL 16 (PostGIS + pgvector), Redis, MinIO (S3-compatible raw archive).

* Canonical SQLAlchemy 2.0 + Alembic schema (`apps/api/app/db/models.py`).

* DPDP Act 2023 compliance policy (`docs/DPDP_COMPLIANCE_POLICY.md`) and regex-based PII scrubber (`services/doc_intel/pii_scrubber.py`) blocking Aadhaar, PAN, personal mobile numbers, and non-official emails.

### Phase 1: Data Acquisition & Document Intelligence

* **Wave 1 (Geo & Org Spine):** LGD states (`36` rows) and IGOD central/state departments (`232` rows).

* **Wave 2 (Open Datasets):** `data.gov.in` OGD paginated client (`200` rows) and OCDS normalization.

* **Wave 3 (Tenders, Projects & Official Directory):**

  * Polite HTTP client with retry/backoff and CAPTCHA detection (`services/connectors/http_client.py`).

  * Dual-engine PDF text/table extractor (`pypdf` + `pdfplumber`) and Indian tender field parser (`services/doc_intel/pdf_extractor.py`, `tender_parser.py`).

  * CPPP tender connector with graceful `DEGRADED_CAPTCHA` detection and CivicDataLab open procurement CSV fallback (`100` tenders, `100` `document_versions`).

  * World Bank India Public Investment Projects API connector (`50` projects, total sanctioned budget `₹1,15,160.89 Cr` / `₹1.15T INR`).

  * Cabinet Secretariat Union Council of Ministers PDF connector (`71` DPDP-compliant official directory records).

* Automated live inventory generator (`make db-doc` → `docs/DATABASE_INVENTORY.md`).

### Phase 2: Diff Engine, Entity Graph, FastAPI v1 & Geospatial Polish

* **Corrigendum Matcher (`services/diff_engine/corrigendum_matcher.py`):** Matches amendment notices to parent tenders via exact `parent_ref_no`, normalized reference stems, and same-department fuzzy title similarity.

* **Diff Calculator (`services/diff_engine/diff_calculator.py`):** Computes structured field deltas (deadline extensions in days, budget INR & `%` deltas, status transitions) and clause-level `ADDED` / `REMOVED` / `MODIFIED` diffs with human-readable highlights.

* **Indian State Extractor & Entity Graph (`services/doc_intel/geo_extractor.py`, `services/diff_engine/entity_graph.py`, `run_phase2.py`):**

  * Extracts canonical Indian States/UTs from project titles, implementing agencies, historical aliases, and major city hints.

  * Backfilled **35/50** World Bank projects across **18 Indian states** (keeping 2 multi-state and 13 national programs under `"India"` while linking all matched states in `entity_links` for **39 `project_geo_links`** and **1 `tender_project_link`**).

  * Fail-open Redis cache invalidation in `run_phase2.py` after graph updates.

* **FastAPI v1 Backend (`apps/api/app/`):**

  * Async SQLAlchemy session (`db/session.py`), fail-open Redis JSON cache (`core/cache.py`), Pydantic v2 schemas (`schemas/api.py`), and `api/v1/router.py` mounted at `/api/v1`:

    * `GET /health` & `GET /ready`

    * `GET /api/v1/tenders` & `GET /api/v1/tenders/{tender_id}`

    * `GET /api/v1/projects` & `GET /api/v1/projects/{project_id}`

    * `GET /api/v1/directory` & `GET /api/v1/departments`

    * `GET /api/v1/geo/summary?level=state|district` (Redis-cached)

    * `GET /api/v1/entities/{entity_id}/diffs`

    * `GET /api/v1/system/sources` (Redis-cached)

### Phase 3: Interactive Next.js 15 Frontend (`apps/web/`)

* Next.js 15 App Router + React 18 + TypeScript + Tailwind CSS with widescreen `max-w-[1600px]` layout (`layout.tsx`, `Navbar.tsx`) and typed API client (`src/lib/types.ts`, `api.ts`, `format.ts`).

* **India Geospatial Dashboard (`/`):** Live KPI cards, interactive 36-State/UT log-scaled choropleth tile map (`IndiaStateMap.tsx`), metric switcher (`All Records`, `Project Budget`, `Projects`, `Tenders`), National/Multi-State summary card, Top Active States leaderboard, and clickable Top Projects & Recent Tenders previews.

* **Tender & Project Explorers (`/tenders`, `/projects`):** Faceted search/filter tables with URL query-param sync, pagination, and slide-over detail drawers (`TenderDetailDrawer.tsx`, `ProjectDetailDrawer.tsx`) featuring `EntityLinksCard` and `DiffTimelineViewer` (version history, red/green structured & clause diffs, extracted JSON provenance).

* **Official Directory & Departments (`/directory`):** Tabbed explorer with DPDP Act 2023 compliance banner and jurisdiction/level filters.

* **System Health & Transparency (`/system`):** Live portal health badges, polling cron schedules, Redis cache status, PostgreSQL table counts, and CAPTCHA/non-affiliation disclosure.

### Phase 4: v1.0 MVP Production Hardening

* **API Hardening (`apps/api/app/core/config.py`, `middleware.py`, `main.py`):**

  * Environment-driven CORS (`ALLOWED_ORIGINS`), API bumped to `v1.0.0`.

  * `ObservabilityMiddleware`: `X-Request-ID`, `X-Process-Time-Ms`, security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`), and structured JSON access logs.

  * `RateLimitMiddleware`: Per-IP sliding-window rate limiter (`RATE_LIMIT_PER_MINUTE=120`) returning `429` with `Retry-After` and `X-RateLimit-*` headers.

  * `GET /ready` readiness probe checking live PostgreSQL (`SELECT 1`) and Redis (`PING`).

* **Containerization & Backups:**

  * Non-root `apps/api/Dockerfile` (Python 3.11-slim) and multi-stage standalone `apps/web/Dockerfile` (Node 20-alpine, `output: "standalone"`), both with `HEALTHCHECK`.

  * Unified 5-service `docker-compose.prod.yml` (`postgres`, `redis`, `s3`, `api`, `web`) + `.dockerignore`.

  * Automated gzip PostgreSQL backup script with 7-day retention (`infra/scripts/backup_postgres.sh`, `make backup-db`).

* **CI/CD (`.github/workflows/ci.yml`):** Automated Ruff lint, Pytest, `npm run typecheck`, `npm run build`, and Docker image build validation on pushes/PRs to `main`.

### Phase 5: Intelligence Layer, Watchlists, Analytics & In-App Document Viewer

* **Schema & Migration (`0003_phase5_intelligence`):** Added `search_chunks` (with PostgreSQL GIN `to_tsvector` full-text index), `watchlist_alerts` (deduplicated per `(watchlist_id, entity_type, entity_id)`), and `issue_reports`.

* **Hybrid Semantic Search & Citation-Enforced Q&A (`services/intelligence/embeddings.py`, `rag_qa.py`, `indexer.py`, `run_phase5.py`):**

  * Deterministic 256-dim L2-normalized semantic embeddings with Indian governance domain-concept synonym clusters + lexical overlap hybrid ranking (`0.55 * semantic + 0.45 * lexical`).

  * Strictly citation-enforced Q&A (`[1]`, `[2]` mapped to verified PostgreSQL entities) that refuses to hallucinate below grounding threshold.

  * `make phase5` idempotently indexed **221 records** (`100` tenders, `50` projects, `71` officials) into `search_chunks`.

* **Smart Watchlists, Analytics & Issue Reporting (`apps/api/app/api/v1/intelligence.py`, `schemas/intelligence.py`):**

  * `GET /api/v1/search/semantic` & `POST /api/v1/qa`

  * `GET/POST/DELETE /api/v1/watchlists`, `POST /api/v1/watchlists/{id}/evaluate`, `GET /api/v1/watchlists/{id}/alerts`, `PATCH /api/v1/alerts/{id}/read` (with `PATCH` enabled in CORS)

  * `GET /api/v1/analytics/overview` (Redis-cached sector/state budget & status aggregations)

  * `GET/POST /api/v1/issues` (human-in-the-loop data/OCR issue reporting queue)

* **In-App CSV & PDF Document Viewer (`services/intelligence/document_viewer.py`, `apps/api/app/api/v1/documents.py`, `DocumentViewerModal.tsx`):**

  * `GET /api/v1/documents/{doc_id}/preview` & `GET /api/v1/documents/{doc_id}/raw` (local disk → MinIO/S3 → remote `source_url` fallback).

  * Portal-rendered (`createPortal`) full-viewport viewer modal supporting searchable, paginated, row-highlighted CSV tables (auto-highlighting tender `official_ref_no` / project code), native inline PDF rendering + page-by-page extracted text search, and formatted JSON/text previews.

* **Phase 5 Frontend Pages (`apps/web/`):** Added **Intelligence** (`/intelligence`), **Watchlists** (`/watchlists`), **View Document** button in `DiffTimelineViewer`, and inline **Flag an Issue** panel (`IssueReportPanel.tsx`) inside `TenderDetailDrawer` and `ProjectDetailDrawer`.

* **Unit Tests:** Added `tests/unit/test_phase5_intelligence.py` (7 tests) and `tests/unit/test_document_viewer.py` (4 tests).


### Phase 6: Final Production — v2.0 Full Platform & Open Ecosystem

* **Schema & Migration (`0004_phase6_open_ecosystem`):** Added `api_keys` (SHA-256 hashed scoped developer keys), `webhook_deliveries` (HMAC-SHA256 outbound delivery audit ledger), and `pipeline_runs` (tiered scheduler execution ledger).
* **Public Connector SDK & Wave 4 Multi-State Portals (`services/connectors/sdk.py`, `services/connectors/wave4/state_ocds_connector.py`):**
  * Added `@register_connector`, `ConnectorManifest`, `ConnectorRegistry`, 95% schema-drift `validate_records_canary()`, and Indian state centroids (`STATE_CENTROIDS`).
  * Added Wave 4 multi-state open procurement adapter covering Himachal Pradesh, Karnataka, Maharashtra, and Rajasthan with paired v1 → v2 corrigendum diffs (`make wave4`, `make sdk-list`).
* **Public Developer API, Tiered Rate Limits & Open Exports (`apps/api/app/api/v1/developer.py`, `app/core/api_keys.py`, `app/core/middleware.py`):**
  * Scoped API key lifecycle (`POST/GET/DELETE /api/v1/developer/keys`) + tiered `X-API-Key` rate-limiting (`600 req/min` vs `120 req/min` public IP).
  * Bulk open exports in JSON, RFC 4180 CSV, and RFC 7946 GeoJSON (`/api/v1/exports/tenders`, `/api/v1/exports/projects`, `/api/v1/exports/directory`).
  * Connector SDK catalog (`GET /api/v1/developer/connectors`) and scheduler ledger (`GET /api/v1/developer/pipeline-runs`).
* **Outbound HMAC Webhooks & Tiered Scheduler (`services/intelligence/webhook_dispatcher.py`, `services/scheduler/worker.py`, `docker-compose.prod.yml`):**
  * SSRF-guarded, HMAC-SHA256 signed webhook dispatcher (`POST /api/v1/watchlists/{id}/dispatch-webhook`, `GET /api/v1/watchlists/{id}/deliveries`).
  * Tiered background scheduler (`TIER_1_HOURLY`, `TIER_2_DAILY`, `TIER_3_WEEKLY`) with `--once` / `--daemon` modes and a dedicated `worker` service in `docker-compose.prod.yml`.
* **Bilingual EN/Hindi UI & Developer Portal (`apps/web/src/components/LanguageProvider.tsx`, `Navbar.tsx`, `layout.tsx`, `apps/web/src/app/developer/page.tsx`):**
  * Added `EN | हिं` language toggle with `localStorage` persistence and `/developer` Open Data & API Key portal.
* **Audit Fixes & Docs:** Fixed Phase 5 ORM attribute mismatches in `apps/api/app/api/v1/intelligence.py` (`SearchChunk.content`, `Watchlist.user_id`, `IssueReport.report_id`), fixed `.gitignore` (`!apps/web/src/lib/`), and added `docs/CONNECTOR_SDK.md` + `docs/SECURITY_AND_DR_RUNBOOK.md`.

## 3. Verified Live Metrics (PostgreSQL, Pytest, Frontend & Docker)

* **Backend Tests (`make test`):** **43 passed, 0 failed** (`1.26s` on Python 3.11.18 / pytest 9.2.0 / FastAPI 0.168.1).

* **Frontend Build (`make web-build`):** `tsc --noEmit` passed; `next build` generated **10/10** static routes cleanly (`/`, `/intelligence`, `/watchlists`, `/tenders`, `/projects`, `/directory`, `/system`).

* **Production Containers (`make prod-build`):** `gov_connect-api:latest` and `gov_connect-web:latest` built cleanly (**2/2**).

| Table | Verified Rows | Notes | 
| ----- | ----- | ----- | 
| `sources` | 7 | 6 `ACTIVE`, 1 `DEGRADED_CAPTCHA` (`cppp_central_tenders_feed`) | 
| `geo_regions` | 36 | LGD States & UTs | 
| `departments` | 232 | 154 Central, 78 State | 
| `raw_documents` | 7 | Archived raw payloads with SHA-256 hashes (previewable in-app) | 
| `tenders` | 100 | CivicDataLab open procurement fallback (Assam) | 
| `document_versions` | 100 | v1 extracted JSON snapshots | 
| `projects` | 50 | World Bank India projects (`₹1,15,160.89 Cr` total; 35 mapped to 18 states, 15 national/multi-state) | 
| `official_directory` | 71 | Cabinet Secretariat Union Council of Ministers (DPDP scrubbed) | 
| `ogd_records` | 200 | `data.gov.in` OGD records | 
| `entity_links` | 361 | 100 `ISSUED_BY`, 139 `LOCATED_IN`, 50 `IMPLEMENTED_BY`, 71 `OVERSEES`, 1 `RELATES_TO_PROJECT` | 
| `search_chunks` | 221 | `100` tenders, `50` projects, `71` officials (256-dim vectors + GIN FTS) | 
| `watchlists` | 0 | Active via `/watchlists` UI & `/api/v1/watchlists` | 
| `watchlist_alerts` | 0 | Populated automatically on watchlist creation & evaluation | 
| `issue_reports` | 0 | Active via drawer "Flag an Issue" & `/api/v1/issues` | 
| **Total** | **1,385** | **11 of 14 tables populated** | 

## 4. Known Limitations

1. **CPPP CAPTCHA Wall:** `eprocure.gov.in` enforces a CAPTCHA; the connector cleanly reports `DEGRADED_CAPTCHA` and falls back to open CivicDataLab procurement feeds.

2. **Multi-Version Corrigenda (`corrigendum_links = 0`):** The 100 bootstrap tenders are currently single-version (v1) notices; corrigendum linking, version diffs, and the UI `DiffTimelineViewer` are unit-tested and ready to trigger automatically as multi-version feeds/corrigenda are ingested.

## 5. Next Steps — Phase 6 (v2.0 Open Ecosystem & Expanded Portals)

1. **Expanded State & PSU Portal Connectors:** Onboard additional open state procurement portals (e.g., Himachal Pradesh, Karnataka, Maharashtra, Rajasthan open OCDS/CSV feeds) and PSU infrastructure trackers to populate multi-state tenders and live multi-version corrigenda.

2. **Public API Keys & Webhook Alert Delivery:** Add scoped API keys for researchers/journalists and outbound webhook/email dispatchers for `watchlists` alerts.

3. **Bilingual Support & Automated Scheduling:** Add Hindi/English UI localization and scheduled background ingestion + `make phase5` re-indexing workers.