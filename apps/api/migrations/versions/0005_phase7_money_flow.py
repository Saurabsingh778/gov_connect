"""Add Phase 7 Public Money Flow tables: fiscal_flows, public_debt_instruments, disbursement_tranches.

Revision ID: 0005_phase7_money_flow
Revises: 0004_phase6_open_ecosystem
Create Date: 2026-12-21
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0005_phase7_money_flow"
down_revision: Union[str, None] = "0004_phase6_open_ecosystem"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "fiscal_flows",
        sa.Column("flow_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("fiscal_year", sa.String(16), nullable=False),
        sa.Column("period", sa.String(16), nullable=False, server_default="ANNUAL"),
        sa.Column("estimate_type", sa.String(24), nullable=False, server_default="BUDGET_ESTIMATE"),
        sa.Column("flow_stage", sa.String(24), nullable=False),
        sa.Column("category", sa.String(160), nullable=False),
        sa.Column("sub_category", sa.String(200), nullable=True),
        sa.Column("method", sa.String(64), nullable=False),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("departments.department_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("amount_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("share_pct", sa.Float(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "source_doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("raw_documents.doc_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint(
            "fiscal_year",
            "period",
            "estimate_type",
            "flow_stage",
            "category",
            "method",
            name="uq_fiscal_flows_key",
        ),
    )
    op.create_index("ix_fiscal_flows_fy_stage", "fiscal_flows", ["fiscal_year", "flow_stage"])
    op.create_index("ix_fiscal_flows_method", "fiscal_flows", ["method"])
    op.create_index("ix_fiscal_flows_period", "fiscal_flows", ["period"])

    op.create_table(
        "public_debt_instruments",
        sa.Column("instrument_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("fiscal_year", sa.String(16), nullable=False),
        sa.Column("instrument_code", sa.String(80), nullable=False),
        sa.Column("lender_or_market", sa.String(200), nullable=False),
        sa.Column("instrument_type", sa.String(64), nullable=False),
        sa.Column("principal_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("interest_rate_pct", sa.Float(), nullable=True),
        sa.Column("maturity_year", sa.Integer(), nullable=True),
        sa.Column("purpose", sa.Text(), nullable=True),
        sa.Column(
            "linked_project_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("projects.project_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "source_doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("raw_documents.doc_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("fiscal_year", "instrument_code", name="uq_public_debt_fy_code"),
    )
    op.create_index("ix_public_debt_fy", "public_debt_instruments", ["fiscal_year"])
    op.create_index("ix_public_debt_type", "public_debt_instruments", ["instrument_type"])

    op.create_table(
        "disbursement_tranches",
        sa.Column("tranche_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("fiscal_year", sa.String(16), nullable=False),
        sa.Column("scheme_or_program", sa.String(240), nullable=False),
        sa.Column("disbursement_method", sa.String(64), nullable=False),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("release_quarter", sa.String(16), nullable=False, server_default="FULL_YEAR"),
        sa.Column("sanctioned_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("released_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("utilized_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("beneficiary_or_scope", sa.Text(), nullable=True),
        sa.Column(
            "source_doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("raw_documents.doc_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("fiscal_year", "scheme_or_program", "release_quarter", name="uq_tranche_fy_scheme_qtr"),
    )
    op.create_index("ix_tranches_fy", "disbursement_tranches", ["fiscal_year"])
    op.create_index("ix_tranches_method", "disbursement_tranches", ["disbursement_method"])


def downgrade() -> None:
    op.drop_table("disbursement_tranches")
    op.drop_table("public_debt_instruments")
    op.drop_table("fiscal_flows")
