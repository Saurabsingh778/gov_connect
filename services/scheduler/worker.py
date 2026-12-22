"""Phase 6 Tiered Automated Ingestion & Re-Indexing Scheduler (`services/scheduler/worker.py`).

Implements the tiered post-production updation schedule from the project plan:
  - TIER_1_HOURLY: High-velocity tenders & corrigenda (Wave 4) + Phase 2 diffs + Phase 5 re-index
  - TIER_2_DAILY:  Public investment projects & OGD datasets (Wave 2 + Wave 3) + Phase 2 + Phase 5
  - TIER_3_WEEKLY: LGD geo spine & IGOD departments (Wave 1) + full refresh

Usage:
  python -m services.scheduler.worker --tier TIER_1_HOURLY --once
  python -m services.scheduler.worker --daemon --interval-seconds 3600
"""

from __future__ import annotations

import argparse
import logging
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger("govconnect.scheduler")

TIER_JOB_PLANS: dict[str, list[str]] = {
    "TIER_1_HOURLY": ["wave4", "wave7", "phase2", "phase5"],
    "TIER_2_DAILY": ["wave2", "wave3", "wave4", "wave5", "wave6", "phase2", "phase5"],
    "TIER_3_WEEKLY": ["seed", "wave1", "wave2", "wave3", "wave4", "wave5", "wave6", "phase2", "phase5"],
}


def get_tier_steps(tier: str) -> list[str]:
    """Return ordered pipeline steps for a given refresh tier."""
    normalized = tier.strip().upper()
    if normalized not in TIER_JOB_PLANS:
        raise ValueError(f"Unknown scheduler tier {tier!r}. Expected one of: {', '.join(TIER_JOB_PLANS)}")
    return list(TIER_JOB_PLANS[normalized])


def _execute_step(step: str) -> dict[str, Any]:
    """Invoke a single pipeline step lazily so unit tests can import without DB deps."""
    from services.connectors.db_utils import SessionLocal
    from services.connectors.run_pipeline import cmd_seed_sources, cmd_wave1, cmd_wave2, cmd_wave3, cmd_wave5, cmd_wave6
    from services.connectors.wave4.state_ocds_connector import ingest_multistate_tenders
    from services.diff_engine import run_phase2 as phase2_mod
    from services.intelligence import run_phase5 as phase5_mod

    if step == "seed":
        cmd_seed_sources()
        return {"step": "seed", "ok": True}
    if step == "wave1":
        cmd_wave1()
        return {"step": "wave1", "ok": True}
    if step == "wave2":
        cmd_wave2()
        return {"step": "wave2", "ok": True}
    if step == "wave3":
        cmd_wave3()
        return {"step": "wave3", "ok": True}
    if step == "wave4":
        env_feed = (os.getenv("WAVE4_FEED_FILE") or "").strip()
        feed_path = Path(env_feed) if env_feed else None
        with SessionLocal() as session:
            # Scheduled runs must never load hand-written sample bootstrap tenders
            return ingest_multistate_tenders(session, feed_path=feed_path, allow_sample=False)
    if step == "wave5":
        cmd_wave5()
        return {"step": "wave5", "ok": True}
    if step == "wave6":
        cmd_wave6()
        return {"step": "wave6", "ok": True}
    if step == "wave7":
        from services.scrapers.portals import run_live_scraper

        with SessionLocal() as session:
            # Scheduled live scrapes must never persist hardcoded fallback headlines
            results = run_live_scraper(session, scraper_code="all", max_items=20, allow_sample=False)
        return {"step": "wave7", "ok": True, "runs": results}
    if step == "phase2":
        phase2_mod.main()
        return {"step": "phase2", "ok": True}
    if step == "phase5":
        phase5_mod.main()
        return {"step": "phase5", "ok": True}
    raise ValueError(f"Unsupported scheduler step: {step}")


def run_tiered_cycle(tier: str = "TIER_1_HOURLY", *, dry_run: bool = False) -> dict[str, Any]:
    """Execute one tiered refresh cycle and record an audit row in `pipeline_runs`."""
    steps = get_tier_steps(tier)
    started_at = datetime.now(timezone.utc)

    if dry_run:
        return {
            "tier": tier.upper(),
            "steps": steps,
            "status": "DRY_RUN",
            "started_at": started_at.isoformat(),
            "results": {},
        }

    from app.db.models import PipelineRun
    from services.connectors.db_utils import SessionLocal

    run_id = uuid.uuid4()
    with SessionLocal() as session:
        ledger = PipelineRun(
            run_id=run_id,
            job_name=f"scheduler:{tier.upper()}",
            tier=tier.upper(),
            status="RUNNING",
            records_processed=0,
            summary_json={"steps": steps},
            started_at=started_at,
        )
        session.add(ledger)
        session.commit()

    results: dict[str, Any] = {}
    status = "SUCCESS"
    total_records = 0

    try:
        for step in steps:
            logger.info("[scheduler] Running step=%s tier=%s", step, tier)
            res = _execute_step(step)
            results[step] = res
            if isinstance(res, dict):
                for k in ("tenders_upserted", "corrigenda_upserted", "tenders_indexed", "projects_indexed"):
                    if isinstance(res.get(k), int):
                        total_records += res[k]
    except Exception as exc:
        status = "FAILED"
        results["error"] = str(exc)
        logger.exception("[scheduler] Tier cycle failed: %s", exc)

    finished_at = datetime.now(timezone.utc)
    with SessionLocal() as session:
        row = session.get(PipelineRun, run_id)
        if row is not None:
            row.status = status
            row.records_processed = total_records
            row.summary_json = results
            row.finished_at = finished_at
            session.commit()

    return {
        "run_id": str(run_id),
        "tier": tier.upper(),
        "status": status,
        "records_processed": total_records,
        "results": results,
    }


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    parser = argparse.ArgumentParser(description="GovConnect Phase 6 Tiered Ingestion & Re-Indexing Scheduler")
    parser.add_argument(
        "--tier",
        default="TIER_1_HOURLY",
        choices=list(TIER_JOB_PLANS.keys()),
        help="Refresh tier to execute",
    )
    parser.add_argument("--once", action="store_true", help="Run one cycle and exit (cron-friendly)")
    parser.add_argument("--daemon", action="store_true", help="Run continuously on interval loop")
    parser.add_argument("--interval-seconds", type=int, default=3600, help="Daemon sleep interval in seconds")
    parser.add_argument("--dry-run", action="store_true", help="Print planned steps without touching DB")
    args = parser.parse_args()

    if args.daemon and not args.once:
        logger.info("Starting GovConnect scheduler daemon (tier=%s, interval=%ss)", args.tier, args.interval_seconds)
        while True:
            summary = run_tiered_cycle(args.tier, dry_run=args.dry_run)
            logger.info("Cycle finished: %s", summary)
            time.sleep(max(60, args.interval_seconds))
    else:
        summary = run_tiered_cycle(args.tier, dry_run=args.dry_run)
        print(summary)


if __name__ == "__main__":
    main()
