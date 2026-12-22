"""Add Phase 9 Live Autonomous Civic Scrapers tables: scraped_signals and scraper_runs."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_phase9_live_scrapers"
down_revision = "0007_phase8_public_workforce"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "scraped_signals",
        sa.Column("signal_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("scraper_code", sa.String(length=80), nullable=False),
        sa.Column("signal_type", sa.String(length=32), nullable=False),
        sa.Column("external_id", sa.String(length=160), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("ministry_or_agency", sa.String(length=200), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("amount_inr", sa.Numeric(20, 2), nullable=True),
        sa.Column("severity_or_tag", sa.String(length=32), nullable=False, server_default="ROUTINE"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("raw_metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column(
            "source_doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("raw_documents.doc_id"),
            nullable=True,
        ),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("departments.department_id"),
            nullable=True,
        ),
        sa.Column(
            "scraped_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("scraper_code", "external_id", name="uq_scraped_signals_scraper_ext"),
    )
    op.create_index("ix_scraped_signals_scraper", "scraped_signals", ["scraper_code"])
    op.create_index("ix_scraped_signals_type", "scraped_signals", ["signal_type"])
    op.create_index("ix_scraped_signals_ministry", "scraped_signals", ["ministry_or_agency"])
    op.create_index("ix_scraped_signals_state", "scraped_signals", ["state"])
    op.create_index("ix_scraped_signals_severity", "scraped_signals", ["severity_or_tag"])
    op.create_index("ix_scraped_signals_published", "scraped_signals", ["published_at"])

    op.create_table(
        "scraper_runs",
        sa.Column("run_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("scraper_code", sa.String(length=80), nullable=False),
        sa.Column("mode", sa.String(length=24), nullable=False, server_default="LIVE_HTTP"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="SUCCESS"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("items_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_new", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("items_updated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("entity_links_created", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_scraper_runs_code", "scraper_runs", ["scraper_code"])
    op.create_index("ix_scraper_runs_status", "scraper_runs", ["status"])
    op.create_index("ix_scraper_runs_started", "scraper_runs", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_scraper_runs_started", table_name="scraper_runs")
    op.drop_index("ix_scraper_runs_status", table_name="scraper_runs")
    op.drop_index("ix_scraper_runs_code", table_name="scraper_runs")
    op.drop_table("scraper_runs")

    op.drop_index("ix_scraped_signals_published", table_name="scraped_signals")
    op.drop_index("ix_scraped_signals_severity", table_name="scraped_signals")
    op.drop_index("ix_scraped_signals_state", table_name="scraped_signals")
    op.drop_index("ix_scraped_signals_ministry", table_name="scraped_signals")
    op.drop_index("ix_scraped_signals_type", table_name="scraped_signals")
    op.drop_index("ix_scraped_signals_scraper", table_name="scraped_signals")
    op.drop_table("scraped_signals")
