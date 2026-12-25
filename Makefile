.PHONY: up down logs migrate revision api web web-install web-build prod-build prod-up prod-down backup-db test lint seed wave1 wave2 wave3 phase2 wave4 wave5 wave6 wave7 scrape-live phase10-1 phase10-2 phase10-3 phase10-4 phase10-4b harvest-proofs phase5 sdk-list scheduler-once ingest-all db-doc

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

web-build:
	cd apps/web && npm run typecheck && npm run build

prod-build:
	docker compose -f docker-compose.prod.yml build

prod-up:
	docker compose -f docker-compose.prod.yml up -d --build

prod-down:
	docker compose -f docker-compose.prod.yml down

backup-db:
	bash infra/scripts/backup_postgres.sh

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

phase5:
	PYTHONPATH=.:apps/api python -m services.intelligence.run_phase5

ingest-all:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline all

db-doc:
	PYTHONPATH=.:apps/api python -m mis.generate_db_doc

test:
	PYTHONPATH=.:apps/api pytest -v tests/

lint:
	ruff check apps/api services tests

wave4:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave4

sdk-list:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline sdk-list

scheduler-once:
	PYTHONPATH=.:apps/api python -m services.scheduler.worker --tier TIER_1_HOURLY --once

wave5:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave5

wave6:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave6

wave7:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7

scrape-live:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7

phase10-1:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper sansad_parliament_qa --max-items 20
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper cga_monthly_accounts --max-items 12

phase10-2:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper cppp_award_of_contract --max-items 20
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper debarment_watchlists --max-items 20

phase10-3:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper district_works_portals --max-items 20
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper parivesh_clearances --max-items 20
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper nhai_land_gazettes --max-items 20

phase10-4:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline wave7 --scraper rbi_sdl_gsec_yields --max-items 30

harvest-proofs:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline harvest-proofs --scraper all --max-signals 40

phase10-4b:
	PYTHONPATH=.:apps/api python -m services.connectors.run_pipeline harvest-proofs --scraper all --max-signals 60
