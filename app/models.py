"""业务表模型。

统一字段约定：id(UUID) / org_id / site_id / created_at / created_by / updated_at / deleted_at（软删除）。
本单新建表 account_deactivation_requests。
"""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """所有业务表共用的声明式基类。"""


STATUS_SUBMITTED = "submitted"
STATUS_WITHDRAWN = "withdrawn"
STATUS_PROCESSING = "processing"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"

ALL_STATUSES = (STATUS_SUBMITTED, STATUS_WITHDRAWN, STATUS_PROCESSING, STATUS_COMPLETED, STATUS_REJECTED)
PENDING_STATUSES = (STATUS_SUBMITTED, STATUS_PROCESSING)


class AccountDeactivationRequest(Base):
    """账号注销申请。

    状态机：submitted（冷静期中）→ withdrawn（已撤回）/ processing（处理中）
    → completed（已完成）/ rejected（未通过）。
    """

    __tablename__ = "account_deactivation_requests"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    member_id: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(32), nullable=False)
    reason_text: Mapped[str | None] = mapped_column(String(200), nullable=True)
    cooling_off_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    blockers_snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processed_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_adr_member_status", "member_id", "status"),
        Index("ix_adr_cooling_off_until", "status", "cooling_off_until"),
        CheckConstraint(
            "status in ('submitted','withdrawn','processing','completed','rejected')",
            name="ck_adr_status",
        ),
        CheckConstraint(
            "reason_code in ('NO_LONGER_NEEDED','PRIVACY_CONCERN','SERVICE_UNSATISFIED','OTHER')",
            name="ck_adr_reason_code",
        ),
    )
