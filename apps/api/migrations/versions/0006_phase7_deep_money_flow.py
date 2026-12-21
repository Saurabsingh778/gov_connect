"""Add Phase 7.2 Deep Money Flow columns (Major Head, Demand No, Ministry, BE/RE/Actual, Hierarchy) and state_fiscal_transfers table."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006_phase7_deep_money_flow"
down_revision = "0005_phase7_money_flow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("fiscal_flows", sa.Column("flow_code", sa.String(length=96), nullable=True))
    op.add_column("fiscal_flows", sa.Column("parent_flow_code", sa.String(length=96), nullable=True))
    op.add_column(
        "fiscal_flows",
        sa.Column("depth_level", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("fiscal_flows", sa.Column("demand_no", sa.String(length=32), nullable=True))
    op.add_column("fiscal_flows", sa.Column("major_head_code", sa.String(length=32), nullable=True))
    op.add_column("fiscal_flows", sa.Column("ministry_name", sa.String(length=180), nullable=True))
    op.add_column("fiscal_flows", sa.Column("account_type", sa.String(length=32), nullable=True))
    op.add_column("fiscal_flows", sa.Column("budget_estimate_inr", sa.Numeric(20, 2), nullable=True))
    op.add_column("fiscal_flows", sa.Column("revised_estimate_inr", sa.Numeric(20, 2), nullable=True))
    op.add_column("fiscal_flows", sa.Column("actual_inr", sa.Numeric(20, 2), nullable=True))

    op.create_index("ix_fiscal_flows_flow_code", "fiscal_flows", ["flow_code"])
    op.create_index("ix_fiscal_flows_parent_flow_code", "fiscal_flows", ["parent_flow_code"])
    op.create_index("ix_fiscal_flows_depth_level", "fiscal_flows", ["depth_level"])
    op.create_index("ix_fiscal_flows_major_head_code", "fiscal_flows", ["major_head_code"])
    op.create_index("ix_fiscal_flows_ministry_name", "fiscal_flows", ["ministry_name"])
    op.create_index("ix_fiscal_flows_account_type", "fiscal_flows", ["account_type"])

    op.create_table(
        "state_fiscal_transfers",
        sa.Column("transfer_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("fiscal_year", sa.String(length=16), nullable=False),
        sa.Column("state", sa.String(length=100), nullable=False),
        sa.Column("fc_cycle", sa.String(length=24), nullable=False),
        sa.Column("devolution_share_pct", sa.Float(), nullable=False),
        sa.Column("tax_devolution_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("fc_grants_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("capex_loan_inr", sa.Numeric(20, 2), nullable=False, server_default="0"),
        sa.Column("total_transfer_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column(
            "source_doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("raw_documents.doc_id"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("fiscal_year", "state", name="uq_state_fiscal_transfer_fy_state"),
    )
    op.create_index("ix_state_fiscal_transfers_fy", "state_fiscal_transfers", ["fiscal_year"])
    op.create_index("ix_state_fiscal_transfers_state", "state_fiscal_transfers", ["state"])


def downgrade() -> None:
    op.drop_index("ix_state_fiscal_transfers_state", table_name="state_fiscal_transfers")
    op.drop_index("ix_state_fiscal_transfers_fy", table_name="state_fiscal_transfers")
    op.drop_table("state_fiscal_transfers")

    op.drop_index("ix_fiscal_flows_account_type", table_name="fiscal_flows")
    op.drop_index("ix_fiscal_flows_ministry_name", table_name="fiscal_flows")
    op.drop_index("ix_fiscal_flows_major_head_code", table_name="fiscal_flows")
    op.drop_index("ix_fiscal_flows_depth_level", table_name="fiscal_flows")
    op.drop_index("ix_fiscal_flows_parent_flow_code", table_name="fiscal_flows")
    op.drop_index("ix_fiscal_flows_flow_code", table_name="fiscal_flows")

    for col in (
        "actual_inr",
        "revised_estimate_inr",
        "budget_estimate_inr",
        "account_type",
        "ministry_name",
        "major_head_code",
        "demand_no",
        "depth_level",
        "parent_flow_code",
        "flow_code",
    ):
        op.drop_column("fiscal_flows", col)
