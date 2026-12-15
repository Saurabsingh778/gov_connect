"""Add geo_regions (LGD), ogd_records (data.gov.in), and department official_url.

Revision ID: 0002_wave1_wave2_geo_and_ogd
Revises: 0001_initial_canonical_schema
Create Date: 2026-12-15
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_wave1_wave2_geo_and_ogd"
down_revision: Union[str, None] = "0001_initial_canonical_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("departments", sa.Column("official_url", sa.Text(), nullable=True))
    op.create_unique_constraint("uq_departments_name_level", "departments", ["name", "level"])

    op.create_table(
        "geo_regions",
        sa.Column("region_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("lgd_code", sa.String(32), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("level", sa.String(32), nullable=False),
        sa.Column("parent_lgd_code", sa.String(32), nullable=True),
        sa.Column("state_lgd_code", sa.String(32), nullable=True),
        sa.Column("aliases_json", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("level", "lgd_code", name="uq_geo_regions_level_lgd"),
    )
    op.create_index("ix_geo_regions_name", "geo_regions", ["name"])
    op.create_index("ix_geo_regions_level", "geo_regions", ["level"])

    op.create_table(
        "ogd_records",
        sa.Column("ogd_record_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("resource_title", sa.String(300), nullable=False),
        sa.Column("sector", sa.String(120), nullable=True),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("district", sa.String(100), nullable=True),
        sa.Column("record_hash", sa.String(64), nullable=False),
        sa.Column("payload_json", postgresql.JSONB(), nullable=False),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("raw_documents.doc_id"), nullable=False),
        sa.Column("ingested_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("resource_id", "record_hash", name="uq_ogd_records_resource_hash"),
    )
    op.create_index("ix_ogd_records_resource_id", "ogd_records", ["resource_id"])
    op.create_index("ix_ogd_records_state_district", "ogd_records", ["state", "district"])


def downgrade() -> None:
    op.drop_table("ogd_records")
    op.drop_table("geo_regions")
    op.drop_constraint("uq_departments_name_level", "departments", type_="unique")
    op.drop_column("departments", "official_url")
