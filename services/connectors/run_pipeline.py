"""CLI entrypoint for GovConnect Wave 1 & Wave 2 data acquisition pipelines."""

import argparse
import json
from pathlib import Path

from services.connectors.db_utils import SessionLocal, get_or_create_source
from services.connectors.wave1.igod_connector import ingest_igod_departments
from services.connectors.wave1.lgd_connector import ingest_lgd_spine
from services.connectors.wave2.ocds_normalizer import ingest_ocds_file
from services.connectors.wave2.ogd_client import DataGovInClient
from services.connectors.wave2.ogd_pipeline import ingest_ogd_resource, run_configured_ogd_resources


def cmd_seed_sources() -> None:
    seeds = json.loads(Path("infra/seeds/starter_sources.json").read_text(encoding="utf-8"))
    with SessionLocal() as session:
        for item in seeds:
            get_or_create_source(
                session,
                source_code=item["source_code"],
                portal_name=item["portal_name"],
                base_url=item["base_url"],
                tier=item.get("tier", "TIER_2_DAILY"),
            )
        session.commit()
    print(f"[seed-sources] Registered {len(seeds)} starter sources.")


def cmd_wave1() -> None:
    with SessionLocal() as session:
        lgd_stats = ingest_lgd_spine(session)
        print(f"[wave1:lgd] {lgd_stats}")
        igod_stats = ingest_igod_departments(session)
        print(f"[wave1:igod] {igod_stats}")


def cmd_wave2(limit: int | None = None, ocds_file: str | None = None) -> None:
    with SessionLocal() as session:
        ogd_stats = run_configured_ogd_resources(session, limit_override=limit)
        print(f"[wave2:ogd] {ogd_stats}")
        if ocds_file:
            ocds_stats = ingest_ocds_file(session, Path(ocds_file))
            print(f"[wave2:ocds] {ocds_stats}")


def cmd_ogd_fetch(resource_id: str, target: str, limit: int, sector: str | None) -> None:
    with SessionLocal() as session, DataGovInClient() as client:
        stats = ingest_ogd_resource(
            session=session,
            client=client,
            resource_id=resource_id,
            sector=sector,
            target_table=target,
            max_records=limit,
        )
        print(f"[ogd-fetch:{resource_id}] {stats}")


def main() -> None:
    parser = argparse.ArgumentParser(description="GovConnect Wave 1 & Wave 2 Data Acquisition CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed-sources", help="Seed starter_sources.json into PostgreSQL")
    sub.add_parser("wave1", help="Run Wave 1: LGD Geo Spine + IGOD Departments")

    p_w2 = sub.add_parser("wave2", help="Run Wave 2: Configured data.gov.in OGD APIs + optional OCDS file")
    p_w2.add_argument("--limit", type=int, default=None, help="Override max records per resource")
    p_w2.add_argument("--ocds-file", type=str, default=None, help="Optional local OCDS JSON file to ingest")

    p_ogd = sub.add_parser("ogd-fetch", help="Fetch any data.gov.in API resource UUID on demand")
    p_ogd.add_argument("--resource-id", required=True, help="data.gov.in resource UUID")
    p_ogd.add_argument("--target", default="ogd_records", choices=["ogd_records", "projects"])
    p_ogd.add_argument("--limit", type=int, default=500)
    p_ogd.add_argument("--sector", type=str, default=None)

    p_all = sub.add_parser("all", help="Run seed-sources -> wave1 -> wave2")
    p_all.add_argument("--limit", type=int, default=200)

    args = parser.parse_args()
    if args.command == "seed-sources":
        cmd_seed_sources()
    elif args.command == "wave1":
        cmd_wave1()
    elif args.command == "wave2":
        cmd_wave2(limit=args.limit, ocds_file=args.ocds_file)
    elif args.command == "ogd-fetch":
        cmd_ogd_fetch(args.resource_id, args.target, args.limit, args.sector)
    elif args.command == "all":
        cmd_seed_sources()
        cmd_wave1()
        cmd_wave2(limit=args.limit)


if __name__ == "__main__":
    main()
