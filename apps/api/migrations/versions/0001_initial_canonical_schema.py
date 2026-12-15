"""Initial canonical schema for GovConnect (Phase 0).

Revision ID: 0001_initial_canonical_schema
Revises:
Create Date: 2026-12-13
"""

from typing import Sequence, Union

import geoalchemy2
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_canonical_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis;")
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm;")

    op.create_table(
        "sources",
        sa.Column("source_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_code", sa.String(100), nullable=False, unique=True),
        sa.Column("portal_name", sa.String(255), nullable=False),
        sa.Column("base_url", sa.Text(), nullable=False),
        sa.Column("tier", sa.String(32), nullable=False, server_default="TIER_2_DAILY"),
        sa.Column("polling_cron", sa.String(64), nullable=False, server_default="0 2 * * *"),
        sa.Column("health_status", sa.String(32), nullable=False, server_default="ACTIVE"),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "raw_documents",
        sa.Column("doc_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sources.source_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("sha256_hash", sa.String(64), nullable=False),
        sa.Column("s3_key", sa.Text(), nullable=False),
        sa.Column("mime_type", sa.String(128), nullable=False),
        sa.Column("extractor_version", sa.String(64), nullable=False, server_default="v0.1.0"),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source_id", "sha256_hash", name="uq_raw_documents_source_hash"),
    )
    op.create_index("ix_raw_documents_sha256_hash", "raw_documents", ["sha256_hash"])

    op.create_table(
        "departments",
        sa.Column("department_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("ministry_or_state", sa.String(255), nullable=False),
        sa.Column("level", sa.String(32), nullable=False),
        sa.Column("parent_dept_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.department_id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_departments_name", "departments", ["name"])

    op.create_table(
        "tenders",
        sa.Column("tender_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("official_ref_no", sa.String(160), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.department_id"), nullable=True),
        sa.Column("source_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("sources.source_id"), nullable=False),
        sa.Column("estimated_value_inr", sa.Numeric(18, 2), nullable=True),
        sa.Column("bid_open_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("bid_close_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="OPEN"),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("district", sa.String(100), nullable=True),
        sa.Column("geom", geoalchemy2.Geometry(geometry_type="POINT", srid=4326), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("source_id", "official_ref_no", name="uq_tenders_source_ref"),
    )
    op.create_index("ix_tenders_bid_close_date", "tenders", ["bid_close_date"])
    op.create_index("ix_tenders_state_district", "tenders", ["state", "district"])

    op.create_table(
        "document_versions",
        sa.Column("version_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("parent_entity_type", sa.String(32), nullable=False),
        sa.Column("parent_entity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("version_num", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("doc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("raw_documents.doc_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("extracted_json", postgresql.JSONB(), nullable=False),
        sa.Column("diff_summary_json", postgresql.JSONB(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("parent_entity_id", "version_num", name="uq_doc_versions_entity_ver"),
    )
    op.create_index("ix_document_versions_parent_entity_id", "document_versions", ["parent_entity_id"])

    op.create_table(
        "projects",
        sa.Column("project_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("official_project_code", sa.String(160), nullable=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("sector", sa.String(120), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.department_id"), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("district", sa.String(100), nullable=True),
        sa.Column("sanctioned_budget_inr", sa.Numeric(18, 2), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("expected_completion", sa.Date(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False, server_default="PLANNED"),
        sa.Column("geom", geoalchemy2.Geometry(geometry_type="POINT", srid=4326), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_projects_sector_state", "projects", ["sector", "state"])

    op.create_table(
        "official_directory",
        sa.Column("record_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.department_id"), nullable=False),
        sa.Column("designation", sa.String(200), nullable=False),
        sa.Column("officer_name", sa.String(200), nullable=True),
        sa.Column("office_email", sa.String(255), nullable=True),
        sa.Column("jurisdiction", sa.String(200), nullable=True),
        sa.Column("sanctioned_strength", sa.Integer(), nullable=True),
        sa.Column("filled_strength", sa.Integer(), nullable=True),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("raw_documents.doc_id"), nullable=False),
        sa.Column("as_of_date", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    op.create_table(
        "entity_links",
        sa.Column("link_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("from_type", sa.String(32), nullable=False),
        sa.Column("from_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("to_type", sa.String(32), nullable=False),
        sa.Column("to_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("relation_type", sa.String(64), nullable=False),
        sa.Column("confidence_score", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("from_type", "from_id", "to_type", "to_id", "relation_type", name="uq_entity_links_edge"),
    )
    op.create_index("ix_entity_links_from", "entity_links", ["from_type", "from_id"])
    op.create_index("ix_entity_links_to", "entity_links", ["to_type", "to_id"])

    op.create_table(
        "watchlists",
        sa.Column("watchlist_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", sa.String(128), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("filter_query_json", postgresql.JSONB(), nullable=False),
        sa.Column("alert_channel", sa.String(32), nullable=False, server_default="EMAIL"),
        sa.Column("frequency", sa.String(32), nullable=False, server_default="DAILY"),
        sa.Column("last_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("watchlists")
    op.drop_table("entity_links")
    op.drop_table("official_directory")
    op.drop_table("projects")
    op.drop_table("document_versions")
    op.drop_table("tenders")
    op.drop_table("departments")
    op.drop_table("raw_documents")
    op.drop_table("sources")
