"""注销申请定时任务。

每小时把到期的 submitted 申请转为 processing，并发出 deactivation.ready 事件。

本单提供两种运行方式：
1. run_once()：执行一轮扫描，可由外部调度器（cron / K8s CronJob）每小时调用一次；
2. run_forever()：进程内常驻循环，默认间隔 3600 秒，可由 python -m app.jobs.deactivation_cron 启动。

说明：生产环境推荐用外部调度器调用 run_once，避免多副本各自起常驻进程；
两者用的是同一段扫描逻辑，行为一致。
"""
from __future__ import annotations

import json
import time
from typing import Any

from app.config import Settings, load_settings
from app.db import make_engine, make_session_factory
from app.events import InMemoryEventPublisher, NullEventPublisher, RedisEventPublisher
from app.services.blockers import NullBlockerChecker
from app.services.deactivation import DeactivationService
from app.services.wechat import StubCodeExchangeClient

DEFAULT_INTERVAL_SECONDS = 3600


def build_service(settings: Settings | None = None, engine: Any = None) -> DeactivationService:
    """按环境变量装配定时任务用的服务。"""
    settings = settings or load_settings()
    if engine is None:
        engine = make_engine(settings.database_url)
    session_factory = make_session_factory(engine)
    publisher: Any = NullEventPublisher()
    if settings.redis_url:
        publisher = RedisEventPublisher(settings.redis_url, settings.event_channel_prefix)
    return DeactivationService(
        session_factory=session_factory,
        blocker_checker=NullBlockerChecker(),
        code_exchange=StubCodeExchangeClient(),
        publisher=publisher,
        cooling_days=settings.deactivation_cooling_days,
    )


def run_once(service: DeactivationService | None = None) -> list[dict[str, Any]]:
    """执行一轮到期扫描，返回本次处理的申请摘要。"""
    service = service or build_service()
    processed = service.process_due_requests()
    print(json.dumps({"processed_count": len(processed), "requests": processed}, ensure_ascii=False))
    return processed


def run_forever(interval_seconds: int = DEFAULT_INTERVAL_SECONDS) -> None:
    """常驻循环：每 interval_seconds 秒执行一轮。"""
    service = build_service()
    while True:
        try:
            run_once(service)
        except Exception as exc:  # noqa: BLE001 - 常驻任务不允许因单轮失败退出
            print(json.dumps({"error": type(exc).__name__, "message": str(exc)[:200]}, ensure_ascii=False))
        time.sleep(interval_seconds)


if __name__ == "__main__":
    run_forever()
