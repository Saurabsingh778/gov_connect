"""Add Phase 10.2 Contractor Award & Debarment Intelligence tables: contractors, contract_awards, debarment_orders."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0009_phase10_contractors"
down_revision = "0008_phase9_live_scrapers"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "contractors",
        sa.Column("contractor_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("canonical_name", sa.String(length=240), nullable=False),
        sa.Column("normalized_name", sa.String(length=240), nullable=False),
        sa.Column("registration_id", sa.String(length=80), nullable=True),
        sa.Column("entity_type", sa.String(length=40), nullable=False, server_default="PRIVATE_LTD"),
        sa.Column("headquarters_state", sa.String(length=100), nullable=True),
        sa.Column("primary_sector", sa.String(length=120), nullable=True),
        sa.Column("total_awards_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_award_value_inr", sa.Numeric(20, 2), nullable=False, server_default="0.00"),
        sa.Column("active_debarments_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("historical_debarments_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("risk_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("risk_level", sa.String(length=24), nullable=False, server_default="LOW"),
        sa.Column("is_debarred", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("data_provenance", sa.String(length=24), nullable=False, server_default="OFFICIAL"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("canonical_name", name="uq_contractors_canonical_name"),
        sa.UniqueConstraint("normalized_name", name="uq_contractors_normalized_name"),
    )
    op.create_index("ix_contractors_canonical_name", "contractors", ["canonical_name"])
    op.create_index("ix_contractors_normalized_name", "contractors", ["normalized_name"])
    op.create_index("ix_contractors_registration_id", "contractors", ["registration_id"])
    op.create_index("ix_contractors_hq_state", "contractors", ["headquarters_state"])
    op.create_index("ix_contractors_primary_sector", "contractors", ["primary_sector"])
    op.create_index("ix_contractors_risk_score", "contractors", ["risk_score"])
    op.create_index("ix_contractors_risk_level", "contractors", ["risk_level"])
    op.create_index("ix_contractors_is_debarred", "contractors", ["is_debarred"])
    op.create_index("ix_contractors_provenance", "contractors", ["data_provenance"])

    op.create_table(
        "contract_awards",
        sa.Column("award_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("award_ref_no", sa.String(length=160), nullable=False),
        sa.Column("tender_ref_no", sa.String(length=160), nullable=True),
        sa.Column("tender_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tenders.tender_id"), nullable=True),
        sa.Column(
            "contractor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contractors.contractor_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.department_id"), nullable=True),
        sa.Column("ministry_or_agency", sa.String(length=200), nullable=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("sector", sa.String(length=120), nullable=True),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("award_value_inr", sa.Numeric(20, 2), nullable=True),
        sa.Column("estimated_value_inr", sa.Numeric(20, 2), nullable=True),
        sa.Column("bidder_count", sa.Integer(), nullable=True),
        sa.Column("award_date", sa.Date(), nullable=True),
        sa.Column("completion_status", sa.String(length=32), nullable=False, server_default="AWARDED"),
        sa.Column("portal_source", sa.String(length=80), nullable=False, server_default="cppp_award_of_contract"),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("raw_documents.doc_id"), nullable=True),
        sa.Column("data_provenance", sa.String(length=24), nullable=False, server_default="OFFICIAL"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("award_ref_no", name="uq_contract_awards_ref_no"),
    )
    op.create_index("ix_contract_awards_award_ref", "contract_awards", ["award_ref_no"])
    op.create_index("ix_contract_awards_tender_ref", "contract_awards", ["tender_ref_no"])
    op.create_index("ix_contract_awards_tender_id", "contract_awards", ["tender_id"])
    op.create_index("ix_contract_awards_contractor_id", "contract_awards", ["contractor_id"])
    op.create_index("ix_contract_awards_department_id", "contract_awards", ["department_id"])
    op.create_index("ix_contract_awards_agency", "contract_awards", ["ministry_or_agency"])
    op.create_index("ix_contract_awards_sector", "contract_awards", ["sector"])
    op.create_index("ix_contract_awards_state", "contract_awards", ["state"])
    op.create_index("ix_contract_awards_award_date", "contract_awards", ["award_date"])
    op.create_index("ix_contract_awards_status", "contract_awards", ["completion_status"])
    op.create_index("ix_contract_awards_portal", "contract_awards", ["portal_source"])
    op.create_index("ix_contract_awards_provenance", "contract_awards", ["data_provenance"])

    op.create_table(
        "debarment_orders",
        sa.Column("debarment_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("order_ref_no", sa.String(length=160), nullable=False),
        sa.Column(
            "contractor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("contractors.contractor_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("issuing_authority", sa.String(length=200), nullable=False),
        sa.Column("department_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("departments.department_id"), nullable=True),
        sa.Column("reason_category", sa.String(length=64), nullable=False),
        sa.Column("reason_summary", sa.Text(), nullable=False),
        sa.Column("order_date", sa.Date(), nullable=True),
        sa.Column("debarment_start_date", sa.Date(), nullable=True),
        sa.Column("debarment_end_date", sa.Date(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("severity", sa.String(length=24), nullable=False, server_default="HIGH"),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("portal_source", sa.String(length=80), nullable=False, server_default="debarment_watchlists"),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("raw_documents.doc_id"), nullable=True),
        sa.Column("data_provenance", sa.String(length=24), nullable=False, server_default="OFFICIAL"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("order_ref_no", name="uq_debarment_orders_ref_no"),
    )
    op.create_index("ix_debarment_orders_ref", "debarment_orders", ["order_ref_no"])
    op.create_index("ix_debarment_orders_contractor_id", "debarment_orders", ["contractor_id"])
    op.create_index("ix_debarment_orders_authority", "debarment_orders", ["issuing_authority"])
    op.create_index("ix_debarment_orders_reason", "debarment_orders", ["reason_category"])
    op.create_index("ix_debarment_orders_order_date", "debarment_orders", ["order_date"])
    op.create_index("ix_debarment_orders_end_date", "debarment_orders", ["debarment_end_date"])
    op.create_index("ix_debarment_orders_active", "debarment_orders", ["is_active"])
    op.create_index("ix_debarment_orders_severity", "debarment_orders", ["severity"])
    op.create_index("ix_debarment_orders_state", "debarment_orders", ["state"])
    op.create_index("ix_debarment_orders_portal", "debarment_orders", ["portal_source"])
    op.create_index("ix_debarment_orders_provenance", "debarment_orders", ["data_provenance"])


def downgrade() -> None:
    op.drop_table("debarment_orders")
    op.drop_table("contract_awards")
    op.drop_table("contractors")
