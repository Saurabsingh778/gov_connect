"""Add Phase 5 intelligence tables: search_chunks, watchlist_alerts, and issue_reports.

Revision ID: 0003_phase5_intelligence
Revises: 0002_wave1_wave2_geo_and_ogd
Create Date: 2026-12-18
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003_phase5_intelligence"
down_revision: Union[str, None] = "0002_wave1_wave2_geo_and_ogd"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "search_chunks",
        sa.Column("chunk_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("metadata_json", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("embedding_json", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("entity_type", "entity_id", name="uq_search_chunks_entity"),
    )
    op.create_index("ix_search_chunks_entity_type", "search_chunks", ["entity_type"])
    op.create_index("ix_search_chunks_entity_id", "search_chunks", ["entity_id"])
    op.execute(
        "CREATE INDEX ix_search_chunks_fts ON search_chunks "
        "USING GIN (to_tsvector('english', coalesce(title, '') || ' ' || coalesce(content, '')))"
    )

    op.create_table(
        "watchlist_alerts",
        sa.Column("alert_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "watchlist_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("watchlists.watchlist_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("entity_title", sa.Text(), nullable=False),
        sa.Column("match_reason", sa.Text(), nullable=False),
        sa.Column("is_read", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("watchlist_id", "entity_type", "entity_id", name="uq_watchlist_alerts_match"),
    )
    op.create_index("ix_watchlist_alerts_watchlist_id", "watchlist_alerts", ["watchlist_id"])
    op.create_index("ix_watchlist_alerts_is_read", "watchlist_alerts", ["is_read"])

    op.create_table(
        "issue_reports",
        sa.Column("report_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("issue_category", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="OPEN"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_issue_reports_entity", "issue_reports", ["entity_type", "entity_id"])
    op.create_index("ix_issue_reports_status", "issue_reports", ["status"])


def downgrade() -> None:
    op.drop_table("issue_reports")
    op.drop_table("watchlist_alerts")
    op.execute("DROP INDEX IF EXISTS ix_search_chunks_fts")
    op.drop_table("search_chunks")
