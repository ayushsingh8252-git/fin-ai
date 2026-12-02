"""Add Students tables: student_reports, student_resume_versions, web_intel_cache.

Revision ID: a1c5e9d3b7f2
Revises: d8e2f4a6b1c3

Idempotent, like the rest of this chain: main.py's lifespan create_all()
creates these tables at startup (deploys don't run alembic), so skip any
table that already exists.
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "a1c5e9d3b7f2"
down_revision: Union[str, Sequence[str], None] = "d8e2f4a6b1c3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables() -> set:
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    existing = _tables()
    if "student_reports" not in existing:
        _create_student_reports()
    if "student_resume_versions" not in existing:
        _create_student_resume_versions()
    if "web_intel_cache" not in existing:
        _create_web_intel_cache()


def _create_student_reports() -> None:
    op.create_table(
        "student_reports",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("role_title", sa.String(), nullable=False),
        sa.Column("company_name", sa.String(), nullable=True),
        sa.Column("company_url", sa.String(), nullable=True),
        sa.Column("jd_text", sa.Text(), nullable=False),
        sa.Column("resume_text", sa.Text(), nullable=False),
        sa.Column("resume_filename", sa.String(), nullable=True),
        sa.Column("sections", sa.JSON(), nullable=True),
        sa.Column("ip_hash", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_student_reports_id", "student_reports", ["id"])
    op.create_index("ix_student_reports_ip_hash", "student_reports", ["ip_hash"])
    op.create_index("ix_student_reports_expires_at", "student_reports", ["expires_at"])


def _create_student_resume_versions() -> None:
    op.create_table(
        "student_resume_versions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("report_id", sa.String(), sa.ForeignKey("student_reports.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("content", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("report_id", "version", name="uq_student_resume_version"),
    )
    op.create_index("ix_student_resume_versions_id", "student_resume_versions", ["id"])
    op.create_index("ix_student_resume_versions_report_id", "student_resume_versions", ["report_id"])


def _create_web_intel_cache() -> None:
    op.create_table(
        "web_intel_cache",
        sa.Column("key", sa.String(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("key"),
    )
    op.create_index("ix_web_intel_cache_expires_at", "web_intel_cache", ["expires_at"])


def downgrade() -> None:
    existing = _tables()
    for table in ("web_intel_cache", "student_resume_versions", "student_reports"):
        if table in existing:
            op.drop_table(table)
