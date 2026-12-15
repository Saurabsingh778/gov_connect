# GovConnect — Phase 0 Foundation

An interactive public-data intelligence platform that aggregates, normalizes, cross-links, and tracks Indian government tenders, public investment projects, circulars, and publicly disclosed official directories.

## Repository Structure

```text
gov_connect/
├── apps/
│   ├── api/                 # FastAPI backend, SQLAlchemy models, Alembic migrations
│   └── web/                 # Next.js (TypeScript + Tailwind) frontend scaffold
├── services/
│   ├── connectors/          # Pluggable portal ingestion framework (Phase 1 ready)
│   └── doc_intel/           # Pydantic extraction schemas, PII scrubber, OCR pipeline
├── infra/
│   ├── docker/              # Postgres init scripts (PostGIS + pgvector)
│   └── seeds/               # Starter portal registry seed data
├── docs/
│   ├── DPDP_COMPLIANCE_POLICY.md
│   └── STARTER_PORTALS_AUDIT.md
├── tests/
│   ├── golden/              # Golden extraction fixtures & benchmark runner
│   └── unit/                # Schema & PII scrubber unit tests
├── docker-compose.yml
├── Makefile
└── .env.example
```

## Quick Start (One-Command Local Stack)

1. Copy environment variables:
   ```bash
   cp .env.example .env
   ```
2. Boot PostgreSQL (PostGIS + pgvector), Redis, and MinIO:
   ```bash
   make up
   ```
3. Create a Python virtual environment and install backend dependencies:
   ```bash
   python3 -m venv .venv && source .venv/bin/activate
   pip install -r apps/api/requirements.txt
   ```
4. Run Alembic database migrations:
   ```bash
   make migrate
   ```
5. Run the FastAPI server:
   ```bash
   make api
   ```
6. Run unit and golden-fixture tests:
   ```bash
   make test
   ```

## Pushing to GitHub

Unzip this Phase 0 bundle into your cloned `gov_connect` repository (preserving your existing plan markdown file), then commit and push:

```bash
git status
git add .
git commit -m "feat(phase-0): scaffold monorepo, docker stack, canonical schema, compliance policy, and golden fixtures"
git push -u origin main
```
