"""Add Phase 10.3 District Drill-Down & Environmental/Land Clearance tables.

Revision ID: 0010_phase10_3_districts
Revises: 0009_phase10_contractors
Create Date: 2026-12-22 15:35:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010_phase10_3_districts"
down_revision = "0009_phase10_contractors"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "district_works",
        sa.Column("work_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("work_ref_no", sa.String(length=160), nullable=False),
        sa.Column("scheme", sa.String(length=32), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=160), nullable=False),
        sa.Column("district_lgd_code", sa.String(length=32), nullable=True),
        sa.Column("block_or_constituency", sa.String(length=200), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("sector", sa.String(length=120), nullable=False, server_default="Rural Infrastructure"),
        sa.Column("implementing_agency", sa.String(length=255), nullable=True),
        sa.Column("contractor_name", sa.String(length=300), nullable=True),
        sa.Column("sanctioned_amount_inr", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("expenditure_inr", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("utilization_pct", sa.Float(), nullable=True),
        sa.Column("physical_length_km", sa.Float(), nullable=True),
        sa.Column("status", sa.String(length=48), nullable=False, server_default="IN_PROGRESS"),
        sa.Column("sanctioned_year", sa.String(length=16), nullable=True),
        sa.Column("completion_date", sa.Date(), nullable=True),
        sa.Column("portal_source", sa.String(length=80), nullable=False, server_default="district_works_portals"),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("data_provenance", sa.String(length=24), nullable=False, server_default="OFFICIAL"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_doc_id"], ["raw_documents.doc_id"]),
        sa.PrimaryKeyConstraint("work_id"),
        sa.UniqueConstraint("work_ref_no"),
    )
    op.create_index("ix_district_works_work_ref_no", "district_works", ["work_ref_no"], unique=True)
    op.create_index("ix_district_works_scheme", "district_works", ["scheme"])
    op.create_index("ix_district_works_state", "district_works", ["state"])
    op.create_index("ix_district_works_district", "district_works", ["district"])
    op.create_index("ix_district_works_district_lgd_code", "district_works", ["district_lgd_code"])
    op.create_index("ix_district_works_sector", "district_works", ["sector"])
    op.create_index("ix_district_works_status", "district_works", ["status"])
    op.create_index("ix_district_works_portal_source", "district_works", ["portal_source"])
    op.create_index("ix_district_works_data_provenance", "district_works", ["data_provenance"])

    op.create_table(
        "environmental_clearances",
        sa.Column("clearance_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("proposal_no", sa.String(length=160), nullable=False),
        sa.Column("clearance_type", sa.String(length=32), nullable=False),
        sa.Column("project_name", sa.Text(), nullable=False),
        sa.Column("proponent_name", sa.String(length=300), nullable=True),
        sa.Column("highway_or_project_code", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=160), nullable=True),
        sa.Column("sector", sa.String(length=120), nullable=False, server_default="Infrastructure"),
        sa.Column("stage", sa.String(length=64), nullable=False, server_default="APPLIED"),
        sa.Column("is_stalled", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("stall_days", sa.Integer(), nullable=True),
        sa.Column("forest_area_ha", sa.Float(), nullable=True),
        sa.Column("project_cost_inr", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("applied_date", sa.Date(), nullable=True),
        sa.Column("decision_date", sa.Date(), nullable=True),
        sa.Column("portal_source", sa.String(length=80), nullable=False, server_default="parivesh_clearances"),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("data_provenance", sa.String(length=24), nullable=False, server_default="OFFICIAL"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_doc_id"], ["raw_documents.doc_id"]),
        sa.PrimaryKeyConstraint("clearance_id"),
        sa.UniqueConstraint("proposal_no"),
    )
    op.create_index("ix_environmental_clearances_proposal_no", "environmental_clearances", ["proposal_no"], unique=True)
    op.create_index("ix_environmental_clearances_clearance_type", "environmental_clearances", ["clearance_type"])
    op.create_index("ix_environmental_clearances_proponent_name", "environmental_clearances", ["proponent_name"])
    op.create_index("ix_environmental_clearances_highway_or_project_code", "environmental_clearances", ["highway_or_project_code"])
    op.create_index("ix_environmental_clearances_state", "environmental_clearances", ["state"])
    op.create_index("ix_environmental_clearances_district", "environmental_clearances", ["district"])
    op.create_index("ix_environmental_clearances_sector", "environmental_clearances", ["sector"])
    op.create_index("ix_environmental_clearances_stage", "environmental_clearances", ["stage"])
    op.create_index("ix_environmental_clearances_is_stalled", "environmental_clearances", ["is_stalled"])
    op.create_index("ix_environmental_clearances_applied_date", "environmental_clearances", ["applied_date"])
    op.create_index("ix_environmental_clearances_portal_source", "environmental_clearances", ["portal_source"])
    op.create_index("ix_environmental_clearances_data_provenance", "environmental_clearances", ["data_provenance"])

    op.create_table(
        "land_gazette_notices",
        sa.Column("notice_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("gazette_ref_no", sa.String(length=160), nullable=False),
        sa.Column("section_type", sa.String(length=32), nullable=False),
        sa.Column("highway_or_project_code", sa.String(length=120), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("issuing_authority", sa.String(length=255), nullable=False, server_default="Ministry of Road Transport and Highways (MoRTH)"),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("district", sa.String(length=160), nullable=True),
        sa.Column("villages_count", sa.Integer(), nullable=True),
        sa.Column("land_area_ha", sa.Float(), nullable=True),
        sa.Column("published_date", sa.Date(), nullable=True),
        sa.Column("portal_source", sa.String(length=80), nullable=False, server_default="nhai_land_gazettes"),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("data_provenance", sa.String(length=24), nullable=False, server_default="OFFICIAL"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_doc_id"], ["raw_documents.doc_id"]),
        sa.PrimaryKeyConstraint("notice_id"),
        sa.UniqueConstraint("gazette_ref_no"),
    )
    op.create_index("ix_land_gazette_notices_gazette_ref_no", "land_gazette_notices", ["gazette_ref_no"], unique=True)
    op.create_index("ix_land_gazette_notices_section_type", "land_gazette_notices", ["section_type"])
    op.create_index("ix_land_gazette_notices_highway_or_project_code", "land_gazette_notices", ["highway_or_project_code"])
    op.create_index("ix_land_gazette_notices_issuing_authority", "land_gazette_notices", ["issuing_authority"])
    op.create_index("ix_land_gazette_notices_state", "land_gazette_notices", ["state"])
    op.create_index("ix_land_gazette_notices_district", "land_gazette_notices", ["district"])
    op.create_index("ix_land_gazette_notices_published_date", "land_gazette_notices", ["published_date"])
    op.create_index("ix_land_gazette_notices_portal_source", "land_gazette_notices", ["portal_source"])
    op.create_index("ix_land_gazette_notices_data_provenance", "land_gazette_notices", ["data_provenance"])


def downgrade() -> None:
    op.drop_table("land_gazette_notices")
    op.drop_table("environmental_clearances")
    op.drop_table("district_works")
