# GovConnect — Engineering Progress Tracker

**Last Updated:** 2026-12-18  
**Repository:** `https://github.com/Saurabsingh778/gov_connect.git`  
**Current Milestone:** Phase 2 Complete & Pushed — Ready for Phase 3 (Interactive Frontend)

---

## 1. Phase Roadmap Overview

| Phase | Scope | Status | Key Verification |
| :--- | :--- | :--- | :--- |
| **Phase 0** | Foundation, Docker stack (PostGIS + pgvector, Redis, MinIO), canonical schema, DPDP policy, golden fixtures | **Completed** | Alembic migrations applied; golden schema & PII tests passing |
| **Phase 1** | Core Ingestion (Waves 1–3) & Document Intelligence (PDF extraction, Indian date/currency parsing, DPDP scrubbing) | **Completed** | 17/17 unit tests; 803 rows ingested across 9 tables; idempotent re-runs |
| **Phase 2** | Corrigendum Matcher, Structured/Clause Diff Engine, Entity Graph (`entity_links`), FastAPI v1 & Redis Cache | **Completed** | 27/27 unit tests (`0.60s`); 321 `entity_links`; live `/api/v1/*` verified |
| **Phase 3** | Interactive Next.js Frontend (India state map, Tender/Project/Directory Explorer, Diff Timeline Viewer) | **Next** | Frontend scaffold ready under `apps/web/` |
| **Phase 4** | v1.0 MVP Production Release (CI/CD, observability, production hardening, deployment) | **Planned** | — |
| **Phase 5** | Intelligence Layer, Watchlists & Alerts (`watchlists` table), Semantic Search (`pgvector`) | **Planned** | — |
| **Phase 6** | v2.0 Full Platform & Open Ecosystem (Public API keys, webhooks, expanded state portals) | **Planned** | — |

---

## 2. Completed Work Breakdown

### Phase 0: Foundation & Compliance
- Monorepo layout (`apps/api`, `apps/web`, `services/connectors`, `services/doc_intel`, `services/diff_engine`, `infra`, `docs`, `tests`).
- Local stack via `docker-compose.yml`: PostgreSQL 16 (PostGIS + pgvector), Redis, MinIO (S3-compatible raw archive).
- Canonical SQLAlchemy 2.0 + Alembic schema (`apps/api/app/db/models.py`).
- DPDP Act 2023 compliance policy (`docs/DPDP_COMPLIANCE_POLICY.md`) and regex-based PII scrubber (`services/doc_intel/pii_scrubber.py`) blocking Aadhaar, PAN, personal mobile numbers, and non-official emails.

### Phase 1: Data Acquisition & Document Intelligence
- **Wave 1 (Geo & Org Spine):** LGD states (`36` rows) and IGOD central/state departments (`232` rows).
- **Wave 2 (Open Datasets):** `data.gov.in` OGD paginated client (`200` rows) and OCDS normalization.
- **Wave 3 (Tenders, Projects & Official Directory):**
  - Polite HTTP client with retry/backoff and CAPTCHA detection (`services/connectors/http_client.py`).
  - Dual-engine PDF text/table extractor (`pypdf` + `pdfplumber`) and Indian tender field parser (`services/doc_intel/pdf_extractor.py`, `tender_parser.py`).
  - CPPP tender connector with graceful `DEGRADED_CAPTCHA` detection and CivicDataLab open procurement CSV fallback (`100` tenders, `100` `document_versions`).
  - World Bank India Public Investment Projects API connector (`50` projects, total sanctioned budget `₹1,15,160.89 Cr` / `₹1.15T INR`).
  - Cabinet Secretariat Union Council of Ministers PDF connector (`71` DPDP-compliant official directory records).
- Automated live inventory generator (`make db-doc` → `docs/DATABASE_INVENTORY.md`).

### Phase 2: Diff Engine, Entity Graph & FastAPI v1
- **Corrigendum Matcher (`services/diff_engine/corrigendum_matcher.py`):** Matches amendment notices to parent tenders via exact `parent_ref_no`, normalized reference stems, and same-department fuzzy title similarity.
- **Diff Calculator (`services/diff_engine/diff_calculator.py`):** Computes structured field deltas (deadline extensions in days, budget INR & `%` deltas, status transitions) and clause-level `ADDED` / `REMOVED` / `MODIFIED` diffs with human-readable highlights.
- **Entity Resolution & Graph Pipeline (`services/diff_engine/entity_graph.py`, `run_phase2.py`):**
  - Resolves state/district aliases against `geo_regions`.
  - Populates `entity_links` idempotently (`on_conflict_do_nothing`) via `make phase2`.
- **FastAPI v1 Backend (`apps/api/app/`):**
  - Async SQLAlchemy session (`db/session.py`), fail-open Redis JSON cache (`core/cache.py`), Pydantic v2 schemas (`schemas/api.py`), and `api/v1/router.py` mounted at `/api/v1`:
    - `GET /health`
    - `GET /api/v1/tenders` (search, state/district/status/department/value filters, sorting, pagination)
    - `GET /api/v1/tenders/{tender_id}` (full tender detail with version history & entity links)
    - `GET /api/v1/projects` (search, sector/state/district/status/budget filters, pagination)
    - `GET /api/v1/directory` (DPDP-safe official directory search & filters)
    - `GET /api/v1/departments` (central/state department lookup)
    - `GET /api/v1/geo/summary?level=state|district` (Redis-cached state/district rollups)
    - `GET /api/v1/entities/{entity_id}/diffs` (version history, computed diffs, graph links)
    - `GET /api/v1/system/sources` (Redis-cached portal health & live table row counts)

---

## 3. Verified Live Metrics (PostgreSQL & Pytest)

**Test Suite (`make test`):** **27 passed, 0 failed** (`0.60s` on Python 3.11.18 / pytest 9.2.0 / FastAPI 0.168.1).

| Table | Verified Rows | Notes |
| :--- | ---: | :--- |
| `sources` | 7 | 6 `ACTIVE`, 1 `DEGRADED_CAPTCHA` (`cppp_central_tenders_feed`) |
| `geo_regions` | 36 | LGD States & UTs |
| `departments` | 232 | 154 Central, 78 State |
| `raw_documents` | 7 | Archived raw payloads with SHA-256 hashes |
| `tenders` | 100 | CivicDataLab open procurement fallback (Assam) |
| `document_versions` | 100 | v1 extracted JSON snapshots |
| `projects` | 50 | World Bank India projects (`₹1,15,160.89 Cr` total) |
| `official_directory` | 71 | Cabinet Secretariat Union Council of Ministers (DPDP scrubbed) |
| `ogd_records` | 200 | `data.gov.in` OGD records |
| `entity_links` | 321 | 100 `ISSUED_BY`, 100 `LOCATED_IN`, 50 `IMPLEMENTED_BY`, 71 `OVERSEES` |
| `watchlists` | 0 | Scheduled for Phase 5 |
| **Total** | **1,124** | **10 of 11 tables populated** |

---

## 4. Known Limitations & Optional Pre-Phase 3 Polish

1. **World Bank Project Geography (`project_geo_links = 0`):** World Bank API records set `state = "India"` rather than individual state names, even when state names appear in the project title (e.g., *"Assam..."*, *"Tamil Nadu..."*). Adding a lightweight title-based state extractor in `entity_graph.py` / `projects_connector.py` will map projects onto individual Indian states on the Phase 3 choropleth map.
2. **CPPP CAPTCHA Wall:** `eprocure.gov.in` enforces a CAPTCHA; the connector cleanly reports `DEGRADED_CAPTCHA` and falls back to open CivicDataLab procurement feeds.
3. **Multi-Version Corrigenda (`corrigendum_links = 0`):** The 100 bootstrap tenders are currently single-version (v1) notices; corrigendum linking and version diffs are unit-tested and ready to trigger automatically as multi-version feeds/corrigenda are ingested.

---

## 5. Next Steps — Phase 3 (Interactive Frontend)

1. Configure Next.js (`apps/web/`) with TypeScript, Tailwind CSS, and typed API client targeting `http://localhost:8000/api/v1`.
2. Build core views:
   - **Home / India Geospatial Dashboard:** Interactive India state map powered by `/api/v1/geo/summary?level=state` + KPI cards from `/api/v1/system/sources`.
   - **Tender Explorer & Detail Drawer:** Faceted search/filter table (`/api/v1/tenders`) with Version History & Corrigendum Diff Timeline viewer (`/api/v1/tenders/{id}`).
   - **Projects & Official Directory Explorers:** Filterable views for `/api/v1/projects`, `/api/v1/directory`, and `/api/v1/departments`.
   - **System Health & Transparency Page:** Live portal freshness & row counts from `/api/v1/system/sources`.
