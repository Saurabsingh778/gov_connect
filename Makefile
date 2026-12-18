.PHONY: up down logs migrate revision api web web-install test lint seed wave1 wave2 wave3 phase2 ingest-all db-doc

up:
	docker compose up -d

down:
	docker compose down

logs:
	docker compose logs -f

migrate:
	cd apps/api && alembic upgrade head

revision:
	cd apps/api && alembic revision --autogenerate -m "$(MSG)"

api:
	PYTHONPATH=.:apps/api uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

web-install:
	cd apps/web && npm install

web:
	cd apps/web && npm run dev

seed:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline seed-sources

wave1:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave1

wave2:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave2

wave3:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave3

phase2:
	PYTHONPATH=.:apps/api python -m services.diff_engine.run_phase2

ingest-all:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline all

db-doc:
	PYTHONPATH=.:apps/api python -m mis.generate_db_doc

test:
	PYTHONPATH=.:apps/api pytest -v tests/

lint:
	ruff check apps/api services tests
