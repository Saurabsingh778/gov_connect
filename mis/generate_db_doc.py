"""Generate a live Markdown database inventory document (docs/DATABASE_INVENTORY.md).

Inspects the local GovConnect PostgreSQL database and raw local archive (`data/raw/`)
to document exact table counts, storage sizes, ingested data.gov.in resources,
department/geography coverage, and remaining data gaps.
"""

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import text

from services.connectors.db_utils import SessionLocal

ALL_TABLES = [
    "sources",
    "geo_regions",
    "departments",
    "raw_documents",
    "tenders",
    "document_versions",
    "projects",
    "official_directory",
    "ogd_records",
    "entity_links",
    "watchlists",
]


def _human_bytes(num_bytes: int) -> str:
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0:
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def _local_raw_archive_stats(raw_root: Path = Path("data/raw")) -> tuple[int, int]:
    if not raw_root.exists():
        return 0, 0
    files = [p for p in raw_root.rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def generate_inventory_markdown(output_path: Path = Path("docs/DATABASE_INVENTORY.md")) -> Path:
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    raw_file_count, raw_total_bytes = _local_raw_archive_stats()

    with SessionLocal() as session:
        # 1. Table row counts & Postgres relation sizes
        table_stats: list[dict[str, Any]] = []
        for tbl in ALL_TABLES:
            count = session.execute(text(f"SELECT count(*) FROM {tbl}")).scalar_one()
            size_str = session.execute(
                text("SELECT pg_size_pretty(pg_total_relation_size(:t))"),
                {"t": tbl},
            ).scalar_one()
            table_stats.append({"table": tbl, "rows": count, "size": size_str})

        # 2. Geography breakdown
        geo_breakdown = session.execute(
            text("SELECT level, count(*) FROM geo_regions GROUP BY level ORDER BY level")
        ).all()

        # 3. Department breakdown
        dept_breakdown = session.execute(
            text("SELECT level, count(*) FROM departments GROUP BY level ORDER BY level")
        ).all()

        # 4. OGD (data.gov.in) resource breakdown
        ogd_breakdown = session.execute(
            text(
                """
                SELECT
                    resource_id,
                    max(resource_title) AS title,
                    max(sector) AS sector,
                    count(*) AS row_count,
                    count(DISTINCT state) AS states_covered,
                    max(ingested_at) AS last_ingested
                FROM ogd_records
                GROUP BY resource_id
                ORDER BY row_count DESC
                """
            )
        ).all()

        # 5. Registered sources
        sources = session.execute(
            text(
                """
                SELECT source_code, portal_name, tier, health_status, last_success_at
                FROM sources
                ORDER BY source_code
                """
            )
        ).all()

    total_rows = sum(item["rows"] for item in table_stats)
    empty_tables = [item["table"] for item in table_stats if item["rows"] == 0]

    lines: list[str] = [
        "# GovConnect — Live Database Inventory",
        "",
        f"**Generated:** {now_str}  ",
        f"**Total Database Rows:** {total_rows:,}  ",
        f"**Local Raw Archive (`data/raw/`):** {raw_file_count} files ({_human_bytes(raw_total_bytes)})",
        "",
        "## 1. Table-by-Table Overview",
        "",
        "| Table | Rows | Postgres Disk Size | Status |",
        "| :--- | ---: | ---: | :--- |",
    ]

    for item in table_stats:
        status = "Populated" if item["rows"] > 0 else "Empty (Pending Ingestion)"
        lines.append(f"| `{item['table']}` | {item['rows']:,} | {item['size']} | {status} |")

    lines.extend(
        [
            "",
            "## 2. Registered Data Sources (`sources`)",
            "",
            "| Source Code | Portal Name | Refresh Tier | Health |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )
    for src_code, portal_name, tier, health, _ in sources:
        lines.append(f"| `{src_code}` | {portal_name} | `{tier}` | {health} |")

    lines.extend(
        [
            "",
            "## 3. Geography & Department Coverage (Wave 1)",
            "",
            "### Geography (`geo_regions`)",
        ]
    )
    if geo_breakdown:
        for level, cnt in geo_breakdown:
            lines.append(f"- **{level}:** {cnt:,} records")
    else:
        lines.append("- No geography records loaded yet.")

    lines.extend(["", "### Departments (`departments`)"])
    if dept_breakdown:
        for level, cnt in dept_breakdown:
            lines.append(f"- **{level}:** {cnt:,} organizations")
    else:
        lines.append("- No departments loaded yet.")

    lines.extend(
        [
            "",
            "## 4. Ingested `data.gov.in` OGD Resources (Wave 2)",
            "",
            "| Resource ID | Title | Sector | Rows | States Covered | Last Ingested |",
            "| :--- | :--- | :--- | ---: | ---: | :--- |",
        ]
    )
    if ogd_breakdown:
        for rid, title, sector, cnt, states_cnt, last_ts in ogd_breakdown:
            ts_str = last_ts.strftime("%Y-%m-%d %H:%M") if last_ts else "—"
            safe_title = (title or "").replace("|", "/")[:80]
            lines.append(
                f"| `{rid}` | {safe_title} | {sector or 'General'} | {cnt:,} | {states_cnt} | {ts_str} |"
            )
    else:
        lines.append("| — | No OGD resources ingested yet | — | 0 | 0 | — |")

    lines.extend(
        [
            "",
            "## 5. Current Data Gaps & Recommended Next Additions",
            "",
        ]
    )
    if empty_tables:
        lines.append("Tables currently empty and ready for ingestion:")
        for tbl in empty_tables:
            lines.append(f"- `{tbl}`")
    else:
        lines.append("All canonical tables currently contain data.")

    lines.extend(
        [
            "",
            "### How to Refresh This Document",
            "```bash",
            "PYTHONPATH=.:apps/api python -m services.connectors.generate_db_doc",
            "```",
            "",
        ]
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


if __name__ == "__main__":
    out = generate_inventory_markdown()
    print(f"[db-doc] Wrote live database inventory to {out}")