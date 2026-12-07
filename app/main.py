"""FastAPI 应用装配。

create_app() 接受已建好的引擎与依赖实现，方便单测注入桩与冻结时钟。
"""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.deactivation import router as deactivation_router
from app.config import Settings, load_settings
from app.db import make_engine, make_session_factory
from app.errors import DeactivationError
from app.events import NullEventPublisher, RedisEventPublisher
from app.security import find_forbidden_keys, scrub
from app.services.blockers import NullBlockerChecker
from app.services.deactivation import DeactivationService
from app.services.wechat import StubCodeExchangeClient


class PrivacyJSONResponse(JSONResponse):
    """序列化前统一清洗：响应里不出现手机号、邮箱、微信号等个人信息键。"""

    def render(self, content: Any) -> bytes:
        """清洗并编码载荷后再序列化。"""
        return super().render(jsonable_encoder(scrub(content)))


def _default_publisher(settings: Settings) -> Any:
    if settings.redis_url:
        return RedisEventPublisher(settings.redis_url, settings.event_channel_prefix)
    return NullEventPublisher()


def create_app(
    settings: Settings | None = None,
    engine: Any = None,
    blocker_checker: Any = None,
    code_exchange: Any = None,
    publisher: Any = None,
    clock: Any = None,
) -> FastAPI:
    """创建应用。"""
    settings = settings or load_settings()
    if engine is None:
        engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)

    app = FastAPI(
        title="会员小程序 · 账号注销申请接口",
        version="1.0.0",
        description="前置检查、15 天冷静期与撤回；实际删除与匿名化由数据中台执行。",
        default_response_class=PrivacyJSONResponse,
    )

    service = DeactivationService(
        session_factory=session_factory,
        blocker_checker=blocker_checker or NullBlockerChecker(),
        code_exchange=code_exchange or StubCodeExchangeClient(),
        publisher=publisher or _default_publisher(settings),
        clock=clock,
        cooling_days=settings.deactivation_cooling_days,
    )
    app.state.deactivation_service = service
    app.state.settings = settings

    app.include_router(deactivation_router)

    @app.exception_handler(DeactivationError)
    async def handle_business_error(_request: Request, exc: DeactivationError) -> JSONResponse:
        """业务异常统一映射为对应 HTTP 状态码。"""
        return PrivacyJSONResponse(status_code=exc.status_code, content=exc.to_payload())

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        """入参校验失败统一返回 422，并清洗载荷。"""
        return PrivacyJSONResponse(
            status_code=422,
            content={"code": "invalid_request", "message": "请求参数校验失败", "detail": jsonable_encoder(exc.errors())},
        )

    @app.get("/healthz", summary="存活探针")
    def healthz() -> dict[str, str]:
        """应用存活探针。"""
        return {"status": "ok"}

    return app


def build_default_app() -> FastAPI:
    """按环境变量装配生产应用。"""
    return create_app()
