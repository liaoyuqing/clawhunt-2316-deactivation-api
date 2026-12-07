"""领域事件发布。

注销流程对外发出两个事件：deactivation.submitted（提交成功）与
deactivation.ready（冷静期到期、进入处理）。
默认实现是进程内记录器（便于单测断言），生产可切到 Redis 发布。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol

EVENT_SUBMITTED = "deactivation.submitted"
EVENT_READY = "deactivation.ready"


@dataclass(frozen=True)
class DomainEvent:
    """一条领域事件。"""

    name: str
    payload: dict[str, Any] = field(default_factory=dict)
    emitted_at: datetime | None = None


class EventPublisher(Protocol):
    """事件发布接口。"""

    def publish(self, event: DomainEvent) -> None:
        """发布一条事件。"""


class InMemoryEventPublisher:
    """进程内事件记录器：单测用它断言事件名与载荷。"""

    def __init__(self) -> None:
        self.events: list[DomainEvent] = []

    def publish(self, event: DomainEvent) -> None:
        self.events.append(event)

    def names(self) -> list[str]:
        return [event.name for event in self.events]

    def of(self, name: str) -> list[DomainEvent]:
        return [event for event in self.events if event.name == name]

    def clear(self) -> None:
        self.events.clear()


class NullEventPublisher:
    """丢弃所有事件（未配置消息通道时使用）。"""

    def publish(self, event: DomainEvent) -> None:
        return None


class RedisEventPublisher:
    """Redis 发布实现：按 channel = 前缀 + 事件名 投递 JSON。"""

    def __init__(self, redis_url: str, channel_prefix: str = "member-space.events") -> None:
        if not redis_url:
            raise ValueError("缺少 Redis 连接串")
        self._redis_url = redis_url
        self._prefix = channel_prefix

    def publish(self, event: DomainEvent) -> None:
        import redis  # 延迟导入：未配置 Redis 时不必安装客户端

        client = redis.Redis.from_url(self._redis_url, decode_responses=True)
        body = json.dumps(event.payload, ensure_ascii=False, default=str)
        client.publish(self._prefix + "." + event.name, body)
