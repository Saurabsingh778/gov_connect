"""Add Phase 10.4b Official Proof & Document Evidence table (proof_documents).

Revision ID: 0012_phase10_4b_proof_documents
Revises: 0011_phase10_4_rbi_yields
Create Date: 2026-12-25 09:15:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0012_phase10_4b_proof_documents"
down_revision = "0011_phase10_4_rbi_yields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "proof_documents",
        sa.Column("proof_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("signal_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("raw_doc_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("scraper_code", sa.String(length=80), nullable=False),
        sa.Column("document_url", sa.Text(), nullable=False),
        sa.Column("document_url_hash", sa.String(length=64), nullable=False),
        sa.Column("document_title", sa.Text(), nullable=True),
        sa.Column("file_type", sa.String(length=16), nullable=False, server_default="PDF"),
        sa.Column("mime_type", sa.String(length=120), nullable=False, server_default="application/pdf"),
        sa.Column("discovery_method", sa.String(length=32), nullable=False, server_default="HTML_ANCHOR"),
        sa.Column("verification_status", sa.String(length=24), nullable=False, server_default="DISCOVERED_ONLY"),
        sa.Column("sha256_hash", sa.String(length=64), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=True),
        sa.Column("page_count", sa.Integer(), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("extracted_text_preview", sa.Text(), nullable=True),
        sa.Column("extracted_amount_inr", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("pii_redactions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("s3_key", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("metadata_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("discovered_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["signal_id"], ["scraped_signals.signal_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["raw_doc_id"], ["raw_documents.doc_id"]),
        sa.PrimaryKeyConstraint("proof_id"),
        sa.UniqueConstraint("signal_id", "document_url_hash", name="uq_proof_documents_signal_url_hash"),
    )
    op.create_index("ix_proof_documents_signal_id", "proof_documents", ["signal_id"])
    op.create_index("ix_proof_documents_raw_doc_id", "proof_documents", ["raw_doc_id"])
    op.create_index("ix_proof_documents_scraper_code", "proof_documents", ["scraper_code"])
    op.create_index("ix_proof_documents_file_type", "proof_documents", ["file_type"])
    op.create_index("ix_proof_documents_verification_status", "proof_documents", ["verification_status"])
    op.create_index("ix_proof_documents_sha256_hash", "proof_documents", ["sha256_hash"])
    op.create_index("ix_proof_documents_discovered_at", "proof_documents", ["discovered_at"])


def downgrade() -> None:
    op.drop_table("proof_documents")
