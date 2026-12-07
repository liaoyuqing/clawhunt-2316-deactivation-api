"""业务异常与 HTTP 状态映射。"""
from __future__ import annotations

from typing import Any


class DeactivationError(Exception):
    """注销流程业务异常基类。"""

    status_code: int = 400
    code: str = "deactivation_error"

    def __init__(self, message: str, extra: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.extra = extra or {}

    def to_payload(self) -> dict[str, Any]:
        """转成接口响应体。"""
        body: dict[str, Any] = {"code": self.code, "message": self.message}
        body.update(self.extra)
        return body


class ValidationError(DeactivationError):
    """入参不合法（HTTP 422）。"""

    status_code = 422
    code = "invalid_request"


class IdentityMismatchError(DeactivationError):
    """微信 code 换得的 openid 与当前账号不一致（HTTP 403）。"""

    status_code = 403
    code = "identity_mismatch"


class ConflictError(DeactivationError):
    """状态冲突（HTTP 409）。"""

    status_code = 409
    code = "conflict"
