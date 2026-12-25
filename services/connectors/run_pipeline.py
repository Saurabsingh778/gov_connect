"""CLI entrypoint for GovConnect Wave 1, Wave 2, Wave 3, and Document Intelligence pipelines."""

import argparse
import json
from pathlib import Path

from services.connectors.db_utils import SessionLocal, get_or_create_source
from services.connectors.wave1.igod_connector import ingest_igod_departments
from services.connectors.wave1.lgd_connector import ingest_lgd_spine
from services.connectors.wave2.ocds_normalizer import ingest_ocds_file
from services.connectors.wave2.ogd_client import DataGovInClient
from services.connectors.wave2.ogd_pipeline import ingest_ogd_resource, run_configured_ogd_resources
from services.connectors.wave3.cppp_connector import ingest_cppp_tenders
from services.connectors.wave3.official_directory_connector import ingest_official_directory
from services.connectors.sdk import registry
from services.connectors.wave3.projects_connector import ingest_live_india_public_projects, ingest_projects_file
from services.connectors.wave4.state_ocds_connector import ingest_multistate_tenders
from services.connectors.wave5.money_flow_connector import ingest_money_flow
from services.connectors.wave6.workforce_connector import ingest_public_workforce
from services.scrapers.portals import run_live_scraper
from services.scrapers.proof_harvester import harvest_proofs_from_db
from services.doc_intel.pdf_extractor import extract_pdf_file
from services.doc_intel.tender_parser import extract_tender_fields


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


def cmd_wave1(districts_csv: str | None = None) -> None:
    with SessionLocal() as session:
        lgd_stats = ingest_lgd_spine(
            session,
            districts_csv_path=Path(districts_csv) if districts_csv else None,
        )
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


def cmd_wave3(
    max_tenders: int = 100,
    cppp_html: str | None = None,
    notice_pdf_dir: str | None = None,
    directory_csv: str | None = None,
    directory_html: str | None = None,
    projects_file: str | None = None,
) -> None:
    with SessionLocal() as session:
        cppp_stats = ingest_cppp_tenders(
            session,
            max_items=max_tenders,
            local_html_path=Path(cppp_html) if cppp_html else None,
            notice_pdf_dir=Path(notice_pdf_dir) if notice_pdf_dir else None,
        )
        print(f"[wave3:cppp] {cppp_stats}")

        dir_stats = ingest_official_directory(
            session,
            csv_path=Path(directory_csv) if directory_csv else None,
            html_path=Path(directory_html) if directory_html else None,
        )
        print(f"[wave3:official_directory] {dir_stats}")

        if projects_file:
            proj_stats = ingest_projects_file(session, Path(projects_file))
            print(f"[wave3:projects] {proj_stats}")
        else:
            proj_stats = ingest_live_india_public_projects(session, limit=50)
            print(f"[wave3:projects] {proj_stats}")


def cmd_wave4(feed_file: str | None = None) -> None:
    with SessionLocal() as session:
        stats = ingest_multistate_tenders(session, feed_path=Path(feed_file) if feed_file else None)
        print(f"[wave4:multistate] {stats}")


def cmd_wave5(feed_file: str | None = None) -> None:
    with SessionLocal() as session:
        stats = ingest_money_flow(session, feed_path=Path(feed_file) if feed_file else None)
        print(f"[wave5:money_flow] {stats}")


def cmd_wave6(feed_file: str | None = None) -> None:
    with SessionLocal() as session:
        stats = ingest_public_workforce(session, feed_path=Path(feed_file) if feed_file else None)
        print(f"[wave6:workforce] {stats}")


def cmd_wave7(scraper: str = "all", max_items: int = 20, harvest_proofs: bool = False) -> None:
    with SessionLocal() as session:
        results = run_live_scraper(
            session,
            scraper_code=scraper,
            max_items=max_items,
            harvest_proofs=harvest_proofs,
        )
        print(f"[wave7:live_scrapers] {json.dumps(results, indent=2)}")


def cmd_harvest_proofs(
    scraper: str = "all",
    max_signals: int = 30,
    max_proofs_per_signal: int = 3,
    only_missing: bool = True,
) -> None:
    with SessionLocal() as session:
        stats = harvest_proofs_from_db(
            session,
            scraper_code=scraper,
            max_signals=max_signals,
            max_proofs_per_signal=max_proofs_per_signal,
            only_missing=only_missing,
        )
        print(f"[harvest-proofs] {json.dumps(stats, indent=2)}")


def cmd_sdk_list() -> None:
    manifests = [m.to_dict() for m in registry.list_manifests()]
    print(json.dumps(manifests, indent=2))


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


def cmd_parse_pdf(pdf_path: str, source_code: str, source_url: str) -> None:
    pdf_doc = extract_pdf_file(Path(pdf_path))
    extracted = extract_tender_fields(
        text=pdf_doc.full_text,
        source_code=source_code,
        source_url=source_url,
        raw_doc_sha256=pdf_doc.sha256_hash,
    )
    output = {
        "page_count": pdf_doc.page_count,
        "is_scanned": pdf_doc.is_scanned,
        "total_pii_redactions": pdf_doc.total_pii_redactions,
        "warnings": pdf_doc.warnings,
        "extracted_tender": extracted.model_dump(mode="json"),
    }
    print(json.dumps(output, indent=2))


def main() -> None:
    parser = argparse.ArgumentParser(description="GovConnect Phase 1 Data Acquisition & Document Intelligence CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("seed-sources", help="Seed starter_sources.json into PostgreSQL")

    p_w1 = sub.add_parser("wave1", help="Run Wave 1: LGD Geo Spine + IGOD Departments")
    p_w1.add_argument("--districts-csv", type=str, default=None, help="Optional local LGD districts CSV file")

    p_w2 = sub.add_parser("wave2", help="Run Wave 2: Configured data.gov.in OGD APIs + optional OCDS file")
    p_w2.add_argument("--limit", type=int, default=None, help="Override max records per resource")
    p_w2.add_argument("--ocds-file", type=str, default=None, help="Optional local OCDS JSON file to ingest")

    p_w3 = sub.add_parser("wave3", help="Run Wave 3: CPPP Tenders + Official Directory + Projects")
    p_w3.add_argument("--max-tenders", type=int, default=100, help="Max CPPP tenders per feed")
    p_w3.add_argument("--cppp-html", type=str, default=None, help="Optional local CPPP HTML snapshot")
    p_w3.add_argument("--notice-pdf-dir", type=str, default=None, help="Optional directory of tender notice PDFs")
    p_w3.add_argument("--directory-csv", type=str, default=None, help="Optional local official directory CSV")
    p_w3.add_argument("--directory-html", type=str, default=None, help="Optional local official directory HTML")
    p_w3.add_argument("--projects-file", type=str, default=None, help="Optional local projects CSV or JSON file")

    p_ogd = sub.add_parser("ogd-fetch", help="Fetch any data.gov.in API resource UUID on demand")
    p_ogd.add_argument("--resource-id", required=True, help="data.gov.in resource UUID")
    p_ogd.add_argument("--target", default="ogd_records", choices=["ogd_records", "projects"])
    p_ogd.add_argument("--limit", type=int, default=500)
    p_ogd.add_argument("--sector", type=str, default=None)

    p_pdf = sub.add_parser("parse-pdf", help="Run Document Intelligence extraction on a local tender PDF")
    p_pdf.add_argument("--pdf", required=True, help="Path to PDF file")
    p_pdf.add_argument("--source-code", default="cppp_central_tenders_feed")
    p_pdf.add_argument("--source-url", default="https://eprocure.gov.in/cppp/local-test.pdf")

    p_w4 = sub.add_parser("wave4", help="Run Wave 4: Multi-State Open Procurement & Corrigenda (SDK)")
    p_w4.add_argument("--feed-file", type=str, default=None, help="Optional local CSV or JSON feed file")

    p_w5 = sub.add_parser("wave5", help="Run Wave 5: Union Budget, CGA & RBI Public Money Flow")
    p_w5.add_argument("--feed-file", type=str, default=None, help="Optional local money-flow JSON file")

    p_w6 = sub.add_parser("wave6", help="Run Wave 6: Phase 8 DPDP-Compliant Public Workforce & Employee Intelligence")
    p_w6.add_argument("--feed-file", type=str, default=None, help="Optional local workforce JSON file")

    p_w7 = sub.add_parser("wave7", help="Run Phase 9 Live Civic Scrapers (PIB, RBI, CAG, DoPT/PESB)")
    p_w7.add_argument("--scraper", type=str, default="all", help="Scraper code or all")
    p_w7.add_argument("--max-items", type=int, default=20, help="Max items per portal")
    p_w7.add_argument("--harvest-proofs", action="store_true", help="Also download & archive official PDF/CSV/TXT proofs")

    p_proof = sub.add_parser("harvest-proofs", help="Phase 10.4b: Discover, verify & archive official PDF/CSV/TXT proofs for scraped signals")
    p_proof.add_argument("--scraper", type=str, default="all", help="Scraper code or all")
    p_proof.add_argument("--max-signals", type=int, default=30, help="Max signals to scan")
    p_proof.add_argument("--max-proofs-per-signal", type=int, default=3, help="Max proof attachments per signal")
    p_proof.add_argument("--rescan-all", action="store_true", help="Rescan signals that already have verified proofs")

    sub.add_parser("sdk-list", help="List all registered Connector SDK plugins as JSON")

    p_all = sub.add_parser("all", help="Run seed-sources -> wave1 -> wave2 -> wave3 -> wave4")
    p_all.add_argument("--limit", type=int, default=200)
    p_all.add_argument("--max-tenders", type=int, default=100)

    args = parser.parse_args()
    if args.command == "seed-sources":
        cmd_seed_sources()
    elif args.command == "wave1":
        cmd_wave1(districts_csv=args.districts_csv)
    elif args.command == "wave2":
        cmd_wave2(limit=args.limit, ocds_file=args.ocds_file)
    elif args.command == "wave3":
        cmd_wave3(
            max_tenders=args.max_tenders,
            cppp_html=args.cppp_html,
            notice_pdf_dir=args.notice_pdf_dir,
            directory_csv=args.directory_csv,
            directory_html=args.directory_html,
            projects_file=args.projects_file,
        )
    elif args.command == "ogd-fetch":
        cmd_ogd_fetch(args.resource_id, args.target, args.limit, args.sector)
    elif args.command == "parse-pdf":
        cmd_parse_pdf(args.pdf, args.source_code, args.source_url)
    elif args.command == "wave4":
        cmd_wave4(feed_file=args.feed_file)
    elif args.command == "wave5":
        cmd_wave5(feed_file=args.feed_file)
    elif args.command == "wave6":
        cmd_wave6(feed_file=args.feed_file)
    elif args.command == "wave7":
        cmd_wave7(scraper=args.scraper, max_items=args.max_items, harvest_proofs=args.harvest_proofs)
    elif args.command == "harvest-proofs":
        cmd_harvest_proofs(
            scraper=args.scraper,
            max_signals=args.max_signals,
            max_proofs_per_signal=args.max_proofs_per_signal,
            only_missing=not args.rescan_all,
        )
    elif args.command == "sdk-list":
        cmd_sdk_list()
    elif args.command == "all":
        cmd_seed_sources()
        cmd_wave1()
        cmd_wave2(limit=args.limit)
        cmd_wave3(max_tenders=args.max_tenders)
        cmd_wave4()
        cmd_wave5()
        cmd_wave6()
        cmd_wave7()


if __name__ == "__main__":
    main()
