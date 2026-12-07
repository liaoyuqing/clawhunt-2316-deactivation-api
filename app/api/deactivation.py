"""会员小程序端 4 个注销相关接口。

1. GET  /api/mini/me/deactivation/precheck  前置检查
2. POST /api/mini/me/deactivation           提交注销申请
3. POST /api/mini/me/deactivation/withdraw  冷静期内撤回
4. GET  /api/mini/me/deactivation           查询当前申请状态
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from app.api import resolve_current_member
from app.errors import DeactivationError
from app.schemas import (
    DeactivationStatusResponse,
    DeactivationSubmitRequest,
    PrecheckResponse,
    SubmitResponse,
    WithdrawResponse,
)

router = APIRouter(prefix="/api/mini/me/deactivation", tags=["mini-deactivation"])


def get_service(request: Request) -> Any:
    """从应用状态取注销服务。"""
    return request.app.state.deactivation_service


@router.get("/precheck", response_model=PrecheckResponse, summary="注销前置检查")
def precheck(
    member_id: str = Depends(resolve_current_member),
    service: Any = Depends(get_service),
) -> PrecheckResponse:
    """返回 blockers、warnings 与是否可提交。"""
    return PrecheckResponse(**service.precheck(member_id))


@router.post("", response_model=SubmitResponse, status_code=201, summary="提交注销申请")
def submit(
    payload: DeactivationSubmitRequest,
    member_id: str = Depends(resolve_current_member),
    service: Any = Depends(get_service),
) -> SubmitResponse:
    """提交注销申请，进入 15 天冷静期。"""
    return SubmitResponse(**service.submit(member_id, payload))


@router.post("/withdraw", response_model=WithdrawResponse, summary="撤回注销申请")
def withdraw(
    member_id: str = Depends(resolve_current_member),
    service: Any = Depends(get_service),
) -> WithdrawResponse:
    """冷静期内撤回注销申请。"""
    return WithdrawResponse(**service.withdraw(member_id))


@router.get("", response_model=DeactivationStatusResponse, summary="查询注销申请状态")
def status(
    member_id: str = Depends(resolve_current_member),
    service: Any = Depends(get_service),
) -> DeactivationStatusResponse:
    """返回当前注销申请状态与冷静期截止时间。"""
    return DeactivationStatusResponse(**service.get_status(member_id))


@router.get("/flag", summary="登录接口用的注销标记")
def flag(
    member_id: str = Depends(resolve_current_member),
    service: Any = Depends(get_service),
) -> dict[str, bool]:
    """给登录接口带出 deactivation_pending。"""
    return {"deactivation_pending": service.get_deactivation_flag(member_id)}


@router.get("/health", summary="存活探针")
def health() -> dict[str, str]:
    """服务存活探针。"""
    return {"status": "ok"}
