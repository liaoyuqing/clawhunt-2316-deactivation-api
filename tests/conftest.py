"""单测夹具：真实 PostgreSQL 16 测试库 + 桩依赖。

数据库连接串只从环境变量 TEST_DATABASE_URL 读取；
测试建独立库 clawhunt2316_test，不动其它库。
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import Settings
from app.db import make_session_factory
from app.events import InMemoryEventPublisher
from app.main import create_app
from app.models import Base
from app.services.blockers import StubBlockerChecker
from app.services.deactivation import DeactivationService
from app.services.wechat import StubCodeExchangeClient

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "")
MEMBER = "m-1001"
OTHER_MEMBER = "m-2002"


@pytest.fixture(scope="session")
def engine():
    """会话级引擎：建表后复用。"""
    if not TEST_DB_URL:
        pytest.skip("缺少 TEST_DATABASE_URL 环境变量，跳过数据库集成用例")
    eng = create_engine(TEST_DB_URL, future=True, pool_pre_ping=True)
    with eng.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS account_deactivation_requests"))
        Base.metadata.create_all(conn)
    yield eng
    with eng.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS account_deactivation_requests"))
    eng.dispose()


@pytest.fixture(autouse=True)
def clean_rows(engine):
    """每个用例前清空表，保证用例之间互不影响。"""
    if not TEST_DB_URL:
        yield
        return
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE TABLE account_deactivation_requests"))
    yield


@pytest.fixture
def clock():
    """可推进的固定时钟。"""

    class MovableClock:
        def __init__(self) -> None:
            self.moment = datetime(2026, 3, 1, 8, 0, 0, tzinfo=timezone.utc)

        def __call__(self) -> datetime:
            return self.moment

        def advance_days(self, days: float) -> None:
            from datetime import timedelta

            self.moment = self.moment + timedelta(days=days)

    return MovableClock()


@pytest.fixture
def publisher():
    """进程内事件记录器。"""
    return InMemoryEventPublisher()


@pytest.fixture
def blocker_checker():
    """默认无 blocker 的桩。"""
    return StubBlockerChecker()


@pytest.fixture
def code_exchange():
    """微信 code 换取桩：当前会员的 code 换到自己的 openid。"""
    client = StubCodeExchangeClient({"code-own": "member_" + MEMBER, "code-other": "member_" + OTHER_MEMBER})
    return client


@pytest.fixture
def service(engine, blocker_checker, code_exchange, publisher, clock):
    """被测服务。"""
    factory = make_session_factory(engine)
    return DeactivationService(
        session_factory=factory,
        blocker_checker=blocker_checker,
        code_exchange=code_exchange,
        publisher=publisher,
        clock=clock,
        cooling_days=15,
    )


@pytest.fixture
def client(engine, blocker_checker, code_exchange, publisher, clock):
    """HTTP 测试客户端。"""
    app = create_app(
        settings=Settings(deactivation_cooling_days=15),
        engine=engine,
        blocker_checker=blocker_checker,
        code_exchange=code_exchange,
        publisher=publisher,
        clock=clock,
    )
    with TestClient(app) as test_client:
        yield test_client


def auth(member_id: str = MEMBER) -> dict[str, str]:
    """模拟登录态请求头。"""
    return {"X-Member-Id": member_id}


def submit_body(code: str = "code-own", confirm_text: str = "确认注销") -> dict[str, str]:
    """构造提交载荷。"""
    return {
        "reason": "NO_LONGER_NEEDED",
        "reason_text": "不再需要会员服务",
        "confirm_text": confirm_text,
        "code": code,
    }


@pytest.fixture
def system_service(engine, blocker_checker, code_exchange, publisher):
    """走系统时钟的服务：不注入固定时钟，由 freezegun 冻结 datetime.now。"""
    factory = make_session_factory(engine)
    return DeactivationService(
        session_factory=factory,
        blocker_checker=blocker_checker,
        code_exchange=code_exchange,
        publisher=publisher,
        clock=None,
        cooling_days=15,
    )


@pytest.fixture
def system_client(engine, blocker_checker, code_exchange, publisher):
    """走系统时钟的 HTTP 客户端。"""
    app = create_app(
        settings=Settings(deactivation_cooling_days=15),
        engine=engine,
        blocker_checker=blocker_checker,
        code_exchange=code_exchange,
        publisher=publisher,
        clock=None,
    )
    with TestClient(app) as test_client:
        yield test_client
