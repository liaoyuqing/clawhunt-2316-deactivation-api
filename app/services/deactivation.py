"""注销申请核心服务。

覆盖前置检查、提交、撤回、状态查询与到期扫描四类动作；
所有取时都走注入的时钟，测试可冻结时间。
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app import clock as clock_module
from app.errors import ConflictError, IdentityMismatchError, ValidationError
from app.events import EVENT_READY, EVENT_SUBMITTED, DomainEvent, EventPublisher
from app.models import (
    AccountDeactivationRequest,
    PENDING_STATUSES,
    STATUS_PROCESSING,
    STATUS_SUBMITTED,
    STATUS_WITHDRAWN,
)
from app.schemas import CONFIRM_TEXT, DeactivationSubmitRequest
from app.utc import to_utc
from app.services.blockers import BlockerChecker
from app.services.wechat import CodeExchangeClient, WechatCodeError

# 前置检查提示语：命中即需要会员先处理对应事项。
BLOCKER_MESSAGES: dict[str, str] = {
    "ACTIVE_SIGNUPS": "存在未结束的报名，请先取消报名后再注销",
    "OPEN_HANDOFFS": "存在未关闭的人工咨询，请先结束咨询后再注销",
    "COMPANY_ADMIN": "你是会员企业管理员，请先在工作台移交管理员权限",
}

# 注销后数据处理提示语（warnings）。
WARNINGS: tuple[str, ...] = (
    "报名记录将匿名化保留，用于活动统计",
    "航海日志与点赞将被删除",
    "订阅消息将停止发送",
)


class DeactivationService:
    """账号注销申请服务。"""

    def __init__(
        self,
        session_factory: "sessionmaker[Session]",
        blocker_checker: BlockerChecker,
        code_exchange: CodeExchangeClient,
        publisher: EventPublisher,
        clock: Any = None,
        cooling_days: int = 15,
        org_id: str = "org-demo",
        site_id: str = "site-mini",
        created_by: str = "mini-member",
    ) -> None:
        self._session_factory = session_factory
        self._blockers = blocker_checker
        self._codes = code_exchange
        self._publisher = publisher
        self._clock = clock or clock_module.now
        self._cooling_days = cooling_days
        self._org_id = org_id
        self._site_id = site_id
        self._created_by = created_by

    # ---------- 查询 ----------

    def _current_request(self, session: Session, member_id: str) -> AccountDeactivationRequest | None:
        """取该会员最新的未删除申请。"""
        stmt = (
            select(AccountDeactivationRequest)
            .where(
                AccountDeactivationRequest.member_id == member_id,
                AccountDeactivationRequest.deleted_at.is_(None),
            )
            .order_by(AccountDeactivationRequest.created_at.desc())
        )
        return session.scalars(stmt).first()

    def get_deactivation_flag(self, member_id: str) -> bool:
        """给登录接口用：是否存在处理中（冷静期未结束）的注销申请。"""
        with self._session_factory() as session:
            request = self._current_request(session, member_id)
            if request is None:
                return False
            return request.status in PENDING_STATUSES

    def get_status(self, member_id: str) -> dict[str, Any]:
        """当前注销申请状态。"""
        with self._session_factory() as session:
            request = self._current_request(session, member_id)
            if request is None:
                return {
                    "has_request": False,
                    "request_id": None,
                    "status": None,
                    "reason": None,
                    "submitted_at": None,
                    "cooling_off_until": None,
                    "processed_at": None,
                    "reject_reason": None,
                    "deactivation_pending": False,
                }
            return {
                "has_request": True,
                "request_id": str(request.id),
                "status": request.status,
                "reason": request.reason_code,
                "submitted_at": to_utc(request.created_at),
                "cooling_off_until": to_utc(request.cooling_off_until),
                "processed_at": to_utc(request.processed_at),
                "reject_reason": request.reject_reason,
                "deactivation_pending": request.status in PENDING_STATUSES,
            }

    # ---------- 前置检查 ----------

    def precheck(self, member_id: str) -> dict[str, Any]:
        """前置检查：返回 blockers、warnings 与是否可提交。"""
        blockers = list(self._blockers.collect(member_id))
        return {
            "blockers": blockers,
            "warnings": list(WARNINGS),
            "can_submit": not blockers,
            "cooling_off_days": self._cooling_days,
        }

    # ---------- 提交 ----------

    def submit(self, member_id: str, payload: DeactivationSubmitRequest) -> dict[str, Any]:
        """提交注销申请。"""
        if payload.confirm_text != CONFIRM_TEXT:
            raise ValidationError("确认文本不正确，必须输入「" + CONFIRM_TEXT + "」", {"field": "confirm_text"})

        openid = self._exchange_openid(payload.code)
        if openid != self._expected_openid(member_id):
            raise IdentityMismatchError("微信身份校验失败，请用当前登录的微信账号重新提交", {"field": "code"})

        blockers = list(self._blockers.collect(member_id))
        if blockers:
            raise ConflictError("存在未完成事项，暂不能提交注销申请", {"blockers": blockers})

        now = self._clock()
        cooling_until = now + timedelta(days=self._cooling_days)
        with self._session_factory() as session:
            existing = self._current_request(session, member_id)
            if existing is not None and existing.status == STATUS_SUBMITTED:
                raise ConflictError("已有处理中的注销申请，不能重复提交", {"status": existing.status})
            request = AccountDeactivationRequest(
                org_id=self._org_id,
                site_id=self._site_id,
                member_id=member_id,
                status=STATUS_SUBMITTED,
                reason_code=payload.reason,
                reason_text=payload.reason_text,
                cooling_off_until=cooling_until,
                blockers_snapshot={"blockers": blockers},
                created_at=now,
                created_by=self._created_by,
                updated_at=now,
            )
            session.add(request)
            session.commit()
            session.refresh(request)
            request_id = str(request.id)
            submitted_at = request.created_at

        self._publisher.publish(
            DomainEvent(
                name=EVENT_SUBMITTED,
                payload={
                    "request_id": request_id,
                    "member_id": member_id,
                    "reason": payload.reason,
                    "cooling_off_until": cooling_until.isoformat(),
                },
                emitted_at=now,
            )
        )
        return {
            "request_id": request_id,
            "status": STATUS_SUBMITTED,
            "reason": payload.reason,
            "reason_text": payload.reason_text,
            "submitted_at": to_utc(submitted_at),
            "cooling_off_until": to_utc(cooling_until),
        }

    # ---------- 撤回 ----------

    def withdraw(self, member_id: str) -> dict[str, Any]:
        """冷静期内撤回注销申请。"""
        now = self._clock()
        with self._session_factory() as session:
            request = self._current_request(session, member_id)
            if request is None or request.status != STATUS_SUBMITTED:
                raise ConflictError("没有可撤回的注销申请", {"status": request.status if request else None})
            if now >= request.cooling_off_until:
                raise ConflictError("冷静期已结束，不能撤回", {"status": request.status, "cooling_off_until": request.cooling_off_until})
            request.status = STATUS_WITHDRAWN
            request.updated_at = now
            session.commit()
            request_id = str(request.id)
        return {"request_id": request_id, "status": STATUS_WITHDRAWN, "withdrawn_at": now}

    # ---------- 到期扫描（定时任务用） ----------

    def process_due_requests(self) -> list[dict[str, Any]]:
        """把到期的 submitted 申请转为 processing，并发出 deactivation.ready。

        返回本次处理的申请摘要，供定时任务写日志。
        """
        now = self._clock()
        processed: list[dict[str, Any]] = []
        with self._session_factory() as session:
            stmt = select(AccountDeactivationRequest).where(
                AccountDeactivationRequest.status == STATUS_SUBMITTED,
                AccountDeactivationRequest.cooling_off_until <= now,
                AccountDeactivationRequest.deleted_at.is_(None),
            )
            rows = list(session.scalars(stmt).all())
            for request in rows:
                request.status = STATUS_PROCESSING
                request.updated_at = now
                request.processed_at = now
                request.processed_by = self._created_by
                processed.append(
                    {
                        "request_id": str(request.id),
                        "member_id": request.member_id,
                        "cooling_off_until": request.cooling_off_until.isoformat(),
                    }
                )
            if processed:
                session.commit()

        for item in processed:
            self._publisher.publish(
                DomainEvent(
                    name=EVENT_READY,
                    payload=dict(item),
                    emitted_at=now,
                )
            )
        return processed

    # ---------- 内部 ----------

    def _exchange_openid(self, code: str) -> str:
        try:
            return self._codes.exchange_openid(code)
        except WechatCodeError as exc:
            raise ValidationError(str(exc), {"field": "code"}) from exc

    def _expected_openid(self, member_id: str) -> str:
        """当前账号绑定的 openid。

        S2-IAM 尚未接入时，用桩：openid 由 member_id 派生（member_<member_id>），
        便于单测构造「换到别人的 openid」。接入点见 README。
        """
        return "member_" + member_id
