"""Add Phase 8 DPDP-compliant Public Employee & Workforce Strength schema.

Extends `official_directory` with official cadre/posting metadata (zero private PII)
and creates `workforce_strength`, `pay_pension_outflows`, and `public_posting_circulars`.
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007_phase8_public_workforce"
down_revision = "0006_phase7_deep_money_flow"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend existing official_directory table (strictly public institutional fields, zero private PII)
    op.add_column("official_directory", sa.Column("cadre_service", sa.String(length=64), nullable=True))
    op.add_column("official_directory", sa.Column("batch_year", sa.Integer(), nullable=True))
    op.add_column("official_directory", sa.Column("service_group", sa.String(length=16), nullable=True))
    op.add_column("official_directory", sa.Column("posting_type", sa.String(length=32), nullable=True))
    op.add_column("official_directory", sa.Column("office_landline", sa.String(length=40), nullable=True))
    op.add_column("official_directory", sa.Column("ministry_or_state", sa.String(length=180), nullable=True))

    op.create_index("ix_official_directory_cadre_service", "official_directory", ["cadre_service"])
    op.create_index("ix_official_directory_service_group", "official_directory", ["service_group"])
    op.create_index("ix_official_directory_posting_type", "official_directory", ["posting_type"])
    op.create_index("ix_official_directory_ministry_or_state", "official_directory", ["ministry_or_state"])

    # 2. Sanctioned vs. Filled vs. Vacant Strength by Ministry/Department/State & Group (PRU & Union Budget)
    op.create_table(
        "workforce_strength",
        sa.Column("strength_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("fiscal_year", sa.String(length=16), nullable=False),
        sa.Column("entity_level", sa.String(length=24), nullable=False),  # CENTRAL_MINISTRY, STATE_CADRE, PSU_CPSE
        sa.Column("ministry_or_state", sa.String(length=180), nullable=False),
        sa.Column("department_name", sa.String(length=220), nullable=False),
        sa.Column("demand_no", sa.String(length=32), nullable=True),
        sa.Column("service_group", sa.String(length=16), nullable=False),  # GROUP_A, GROUP_B, GROUP_C, TOTAL
        sa.Column("sanctioned_strength", sa.Integer(), nullable=False),
        sa.Column("filled_strength", sa.Integer(), nullable=False),
        sa.Column("vacant_strength", sa.Integer(), nullable=False),
        sa.Column("vacancy_rate_pct", sa.Float(), nullable=False),
        sa.Column("pay_and_allowances_inr", sa.Numeric(20, 2), nullable=True),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("departments.department_id"),
            nullable=True,
        ),
        sa.Column(
            "source_doc_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("raw_documents.doc_id"),
            nullable=True,
        ),
        sa.Column("as_of_date", sa.Date(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "fiscal_year",
            "entity_level",
            "ministry_or_state",
            "department_name",
            "service_group",
            name="uq_workforce_strength_key",
        ),
    )
    op.create_index("ix_workforce_strength_fy", "workforce_strength", ["fiscal_year"])
    op.create_index("ix_workforce_strength_level", "workforce_strength", ["entity_level"])
    op.create_index("ix_workforce_strength_ministry", "workforce_strength", ["ministry_or_state"])
    op.create_index("ix_workforce_strength_group", "workforce_strength", ["service_group"])

    # 3. Pay & Pension Outflows directly linked to Phase 7 fiscal_flows
    op.create_table(
        "pay_pension_outflows",
        sa.Column("outflow_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("fiscal_year", sa.String(length=16), nullable=False),
        sa.Column("component_type", sa.String(length=32), nullable=False),
        sa.Column("ministry_or_head", sa.String(length=180), nullable=False),
        sa.Column("major_head_code", sa.String(length=32), nullable=True),
        sa.Column("linked_flow_code", sa.String(length=96), nullable=True),
        sa.Column("amount_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("revenue_expenditure_inr", sa.Numeric(20, 2), nullable=False),
        sa.Column("share_of_rev_exp_pct", sa.Float(), nullable=False),
        sa.Column("headcount_covered", sa.Integer(), nullable=True),
        sa.Column("per_capita_annual_inr", sa.Numeric(14, 2), nullable=True),
        sa.Column("estimate_type", sa.String(length=24), nullable=False, server_default="BUDGET_ESTIMATE"),
        sa.Column("notes", sa.Text(), nullable=True),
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
        sa.UniqueConstraint(
            "fiscal_year",
            "component_type",
            "ministry_or_head",
            name="uq_pay_pension_outflow_key",
        ),
    )
    op.create_index("ix_pay_pension_outflows_fy", "pay_pension_outflows", ["fiscal_year"])
    op.create_index("ix_pay_pension_outflows_component", "pay_pension_outflows", ["component_type"])
    op.create_index("ix_pay_pension_outflows_flow_code", "pay_pension_outflows", ["linked_flow_code"])

    # 4. Public Transfer/Posting Circulars & PSU Board Disclosures (linked into entity_links)
    op.create_table(
        "public_posting_circulars",
        sa.Column("circular_id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("order_ref_no", sa.String(length=120), nullable=False, unique=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("circular_type", sa.String(length=32), nullable=False),
        sa.Column("cadre_service", sa.String(length=64), nullable=False),
        sa.Column("officer_name", sa.String(length=200), nullable=False),
        sa.Column("batch_year", sa.Integer(), nullable=True),
        sa.Column("from_designation", sa.String(length=220), nullable=True),
        sa.Column("from_department", sa.String(length=220), nullable=True),
        sa.Column("to_designation", sa.String(length=220), nullable=False),
        sa.Column("to_department", sa.String(length=220), nullable=False),
        sa.Column("ministry_or_state", sa.String(length=180), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column(
            "official_record_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("official_directory.record_id"),
            nullable=True,
        ),
        sa.Column(
            "department_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("departments.department_id"),
            nullable=True,
        ),
        sa.Column("source_url", sa.Text(), nullable=True),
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
    )
    op.create_index("ix_posting_circulars_ref", "public_posting_circulars", ["order_ref_no"])
    op.create_index("ix_posting_circulars_type", "public_posting_circulars", ["circular_type"])
    op.create_index("ix_posting_circulars_cadre", "public_posting_circulars", ["cadre_service"])
    op.create_index("ix_posting_circulars_ministry", "public_posting_circulars", ["ministry_or_state"])
    op.create_index("ix_posting_circulars_date", "public_posting_circulars", ["effective_date"])


def downgrade() -> None:
    op.drop_index("ix_posting_circulars_date", table_name="public_posting_circulars")
    op.drop_index("ix_posting_circulars_ministry", table_name="public_posting_circulars")
    op.drop_index("ix_posting_circulars_cadre", table_name="public_posting_circulars")
    op.drop_index("ix_posting_circulars_type", table_name="public_posting_circulars")
    op.drop_index("ix_posting_circulars_ref", table_name="public_posting_circulars")
    op.drop_table("public_posting_circulars")

    op.drop_index("ix_pay_pension_outflows_flow_code", table_name="pay_pension_outflows")
    op.drop_index("ix_pay_pension_outflows_component", table_name="pay_pension_outflows")
    op.drop_index("ix_pay_pension_outflows_fy", table_name="pay_pension_outflows")
    op.drop_table("pay_pension_outflows")

    op.drop_index("ix_workforce_strength_group", table_name="workforce_strength")
    op.drop_index("ix_workforce_strength_ministry", table_name="workforce_strength")
    op.drop_index("ix_workforce_strength_level", table_name="workforce_strength")
    op.drop_index("ix_workforce_strength_fy", table_name="workforce_strength")
    op.drop_table("workforce_strength")

    op.drop_index("ix_official_directory_ministry_or_state", table_name="official_directory")
    op.drop_index("ix_official_directory_posting_type", table_name="official_directory")
    op.drop_index("ix_official_directory_service_group", table_name="official_directory")
    op.drop_index("ix_official_directory_cadre_service", table_name="official_directory")
    for col in (
        "ministry_or_state",
        "office_landline",
        "posting_type",
        "service_group",
        "batch_year",
        "cadre_service",
    ):
        op.drop_column("official_directory", col)
