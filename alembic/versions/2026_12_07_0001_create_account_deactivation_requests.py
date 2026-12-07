"""新建账号注销申请表

Revision ID: 2026_12_07_0001
Revises: None
Create Date: 2026-12-07 09:50:00.000000

"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "2026_12_07_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """建表：账号注销申请。"""
    op.create_table(
        "account_deactivation_requests",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.Column("member_id", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column("reason_code", sa.String(length=32), nullable=False),
        sa.Column("reason_text", sa.String(length=200), nullable=True),
        sa.Column("cooling_off_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("blockers_snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("processed_by", sa.String(length=64), nullable=True),
        sa.Column("reject_reason", sa.String(length=200), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status in ('submitted','withdrawn','processing','completed','rejected')",
            name="ck_adr_status",
        ),
        sa.CheckConstraint(
            "reason_code in ('NO_LONGER_NEEDED','PRIVACY_CONCERN','SERVICE_UNSATISFIED','OTHER')",
            name="ck_adr_reason_code",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_adr_member_status", "account_deactivation_requests", ["member_id", "status"], unique=False)
    op.create_index("ix_adr_cooling_off_until", "account_deactivation_requests", ["status", "cooling_off_until"], unique=False)


def downgrade() -> None:
    """删表。"""
    op.drop_index("ix_adr_cooling_off_until", table_name="account_deactivation_requests")
    op.drop_index("ix_adr_member_status", table_name="account_deactivation_requests")
    op.drop_table("account_deactivation_requests")
