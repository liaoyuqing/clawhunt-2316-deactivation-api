"""逐条 AC 的接口取证脚本。

用法：
    python scripts/capture_api_evidence.py --out docs/evidence/api-capture.json

脚本对 4 个接口各发一次真实请求（含 409/403/422 分支），
再把时钟推进到冷静期之后跑一轮定时任务，
把 HTTP 状态码、响应体与领域事件原样记录下来。
连接串与桩数据从环境变量读，不写死地址与口令。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import Settings
from app.events import InMemoryEventPublisher
from app.jobs.deactivation_cron import run_once
from app.main import create_app
from app.models import Base
from app.security import find_forbidden_keys
from app.services.blockers import StubBlockerChecker
from app.services.wechat import StubCodeExchangeClient

MEMBER = "m-1001"
CLEAN_MEMBER = "m-clean"


class MovableClock:
    """可推进的固定时钟。"""

    def __init__(self) -> None:
        self.moment = datetime(2026, 3, 1, 8, 0, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.moment

    def advance_days(self, days: float) -> None:
        """把时钟往前推。"""
        self.moment = self.moment + timedelta(days=days)


def prepare_schema(db_url: str) -> object:
    """建表并清空，返回引擎。"""
    engine = create_engine(db_url, future=True, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS account_deactivation_requests"))
        Base.metadata.create_all(conn)
    return engine


def make_app(engine: object, publisher: object, blockers: set[str], codes: dict[str, str], clock: object) -> object:
    """按桩配置装配应用。"""
    return create_app(
        settings=Settings(deactivation_cooling_days=15),
        engine=engine,
        blocker_checker=StubBlockerChecker(active_signups=blockers),
        code_exchange=StubCodeExchangeClient(codes),
        publisher=publisher,
        clock=clock,
    )


def main() -> int:
    """执行取证并写出 JSON。"""
    parser = argparse.ArgumentParser(description="capture API responses for AC evidence")
    parser.add_argument("--out", default="docs/evidence/api-capture.json")
    args = parser.parse_args()

    db_url = os.environ.get("TEST_DATABASE_URL", "")
    if not db_url:
        print("缺少 TEST_DATABASE_URL 环境变量", file=sys.stderr)
        return 2

    engine = prepare_schema(db_url)
    publisher = InMemoryEventPublisher()
    clock = MovableClock()
    captures: list[dict[str, object]] = []

    def record(name: str, response: object) -> None:
        """记录一次请求的原始结果。"""
        payload = response.json()
        captures.append(
            {
                "step": name,
                "method": response.request.method,
                "path": response.request.url.path,
                "status_code": response.status_code,
                "body": payload,
                "forbidden_keys_found": find_forbidden_keys(payload),
            }
        )

    headers = {"X-Member-Id": MEMBER}
    body = {"reason": "NO_LONGER_NEEDED", "reason_text": "不再需要会员服务", "confirm_text": "确认注销", "code": "code-own"}

    blocked_app = make_app(engine, publisher, {MEMBER}, {"code-own": "member_" + MEMBER, "code-other": "member_other"}, clock)
    with TestClient(blocked_app) as client:
        record("precheck_with_active_signups", client.get("/api/mini/me/deactivation/precheck", headers=headers))
        record("submit_blocked_by_active_signups", client.post("/api/mini/me/deactivation", json=body, headers=headers))
        record("submit_wrong_confirm_text", client.post("/api/mini/me/deactivation", json=dict(body, confirm_text="注销"), headers=headers))
        record("submit_openid_mismatch", client.post("/api/mini/me/deactivation", json=dict(body, code="code-other"), headers=headers))

    # 换一个没有 blocker 的会员，走通提交 -> 撤回 -> 到期扫描三条链路
    clean_headers = {"X-Member-Id": CLEAN_MEMBER}
    clean_app = make_app(engine, publisher, set(), {"code-clean": "member_" + CLEAN_MEMBER}, clock)
    with TestClient(clean_app) as clean_client:
        record("submit_ok", clean_client.post("/api/mini/me/deactivation", json=dict(body, code="code-clean"), headers=clean_headers))
        record("status_after_submit", clean_client.get("/api/mini/me/deactivation", headers=clean_headers))
        record("withdraw_inside_cooling_period", clean_client.post("/api/mini/me/deactivation/withdraw", headers=clean_headers))
        record("status_after_withdraw", clean_client.get("/api/mini/me/deactivation", headers=clean_headers))

    # 另一个会员保持 submitted 状态，推进时钟到冷静期之后跑定时任务
    cron_headers = {"X-Member-Id": "m-cron"}
    cron_app = make_app(engine, publisher, set(), {"code-cron": "member_m-cron"}, clock)
    with TestClient(cron_app) as cron_client:
        record("submit_for_cron", cron_client.post("/api/mini/me/deactivation", json=dict(body, code="code-cron"), headers=cron_headers))
        clock.advance_days(15)
        service = cron_app.state.deactivation_service
        processed = run_once(service)
        record("status_after_cron_scan", cron_client.get("/api/mini/me/deactivation", headers=cron_headers))

    result = {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "clock_started_at": "2026-03-01T08:00:00+00:00",
        "clock_advanced_days": 15,
        "member": MEMBER,
        "clean_member": CLEAN_MEMBER,
        "cron_member": "m-cron",
        "cron_processed": processed,
        "events": [{"name": event.name, "payload": event.payload} for event in publisher.events],
        "captures": captures,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print("written: " + str(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
