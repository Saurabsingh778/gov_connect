"""Add Phase 10.4 RBI Weekly SDL & G-Sec Borrowing Yields table.

Revision ID: 0011_phase10_4_rbi_yields
Revises: 0010_phase10_3_districts
Create Date: 2026-12-24 12:35:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0011_phase10_4_rbi_yields"
down_revision = "0010_phase10_3_districts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "sovereign_yield_auctions",
        sa.Column("auction_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("auction_ref_no", sa.String(length=160), nullable=False),
        sa.Column("instrument_category", sa.String(length=24), nullable=False),
        sa.Column("security_name", sa.String(length=200), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=True),
        sa.Column("fiscal_year", sa.String(length=16), nullable=False),
        sa.Column("auction_date", sa.Date(), nullable=True),
        sa.Column("maturity_year", sa.Integer(), nullable=True),
        sa.Column("tenor_years", sa.Integer(), nullable=True),
        sa.Column("is_reissue", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("notified_amount_inr", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("accepted_amount_inr", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("cut_off_yield_pct", sa.Float(), nullable=True),
        sa.Column("weighted_avg_yield_pct", sa.Float(), nullable=True),
        sa.Column("cut_off_price_inr", sa.Float(), nullable=True),
        sa.Column("benchmark_gsec_10y_yield_pct", sa.Float(), nullable=True),
        sa.Column("spread_over_gsec_bps", sa.Float(), nullable=True),
        sa.Column("bid_cover_ratio", sa.Float(), nullable=True),
        sa.Column("portal_source", sa.String(length=80), nullable=False, server_default="rbi_sdl_gsec_yields"),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("source_doc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("data_provenance", sa.String(length=24), nullable=False, server_default="OFFICIAL"),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_doc_id"], ["raw_documents.doc_id"]),
        sa.PrimaryKeyConstraint("auction_id"),
        sa.UniqueConstraint("auction_ref_no"),
    )
    op.create_index("ix_sovereign_yield_auctions_auction_ref_no", "sovereign_yield_auctions", ["auction_ref_no"], unique=True)
    op.create_index("ix_sovereign_yield_auctions_instrument_category", "sovereign_yield_auctions", ["instrument_category"])
    op.create_index("ix_sovereign_yield_auctions_state", "sovereign_yield_auctions", ["state"])
    op.create_index("ix_sovereign_yield_auctions_fiscal_year", "sovereign_yield_auctions", ["fiscal_year"])
    op.create_index("ix_sovereign_yield_auctions_auction_date", "sovereign_yield_auctions", ["auction_date"])
    op.create_index("ix_sovereign_yield_auctions_maturity_year", "sovereign_yield_auctions", ["maturity_year"])
    op.create_index("ix_sovereign_yield_auctions_tenor_years", "sovereign_yield_auctions", ["tenor_years"])
    op.create_index("ix_sovereign_yield_auctions_cut_off_yield_pct", "sovereign_yield_auctions", ["cut_off_yield_pct"])
    op.create_index("ix_sovereign_yield_auctions_spread_over_gsec_bps", "sovereign_yield_auctions", ["spread_over_gsec_bps"])
    op.create_index("ix_sovereign_yield_auctions_portal_source", "sovereign_yield_auctions", ["portal_source"])
    op.create_index("ix_sovereign_yield_auctions_data_provenance", "sovereign_yield_auctions", ["data_provenance"])


def downgrade() -> None:
    op.drop_table("sovereign_yield_auctions")
