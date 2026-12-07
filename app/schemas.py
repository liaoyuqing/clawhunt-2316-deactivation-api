"""接口出入参模型（Pydantic v2）。"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator

REASON_CODES = ("NO_LONGER_NEEDED", "PRIVACY_CONCERN", "SERVICE_UNSATISFIED", "OTHER")
CONFIRM_TEXT = "确认注销"


class DeactivationSubmitRequest(BaseModel):
    """注销申请入参。"""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(description="注销原因枚举")
    reason_text: str | None = Field(default=None, max_length=200, description="补充说明，不超过 200 字")
    confirm_text: str = Field(description="二次确认文本，必须等于「确认注销」")
    code: str = Field(min_length=1, max_length=256, description="新的 wx.login code")

    @field_validator("reason")
    @classmethod
    def check_reason(cls, value: str) -> str:
        if value not in REASON_CODES:
            raise ValueError("reason 必须是 " + ", ".join(REASON_CODES) + " 之一")
        return value


class PrecheckResponse(BaseModel):
    """前置检查结果。"""

    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    can_submit: bool = False
    cooling_off_days: int = 15


class SubmitResponse(BaseModel):
    """提交成功结果。"""

    request_id: str
    status: str
    reason: str
    reason_text: str | None = None
    submitted_at: datetime
    cooling_off_until: datetime


class WithdrawResponse(BaseModel):
    """撤回结果。"""

    request_id: str
    status: str
    withdrawn_at: datetime


class DeactivationStatusResponse(BaseModel):
    """当前注销申请状态。"""

    has_request: bool = False
    request_id: str | None = None
    status: str | None = None
    reason: str | None = None
    submitted_at: datetime | None = None
    cooling_off_until: datetime | None = None
    processed_at: datetime | None = None
    reject_reason: str | None = None
    deactivation_pending: bool = False


class ErrorResponse(BaseModel):
    """统一错误体。"""

    code: str
    message: str
    blockers: list[str] = Field(default_factory=list)
    detail: dict[str, Any] = Field(default_factory=dict)
