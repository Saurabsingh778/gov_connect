.PHONY: up down logs migrate revision api test lint seed wave1 wave2 ingest-all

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
	cd apps/api && uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

seed:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline seed-sources

wave1:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave1

wave2:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave2

ingest-all:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline all

test:
	PYTHONPATH=.:apps/api pytest -v tests/

lint:
	ruff check apps/api services tests
