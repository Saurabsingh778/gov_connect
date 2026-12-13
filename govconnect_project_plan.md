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
