"""可注入时钟。

业务代码一律通过 app.clock.now() 取当前时间，测试用 freezegun 冻结时间，
或直接注入固定时钟，两种方式都走同一条取时路径。
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Callable

Clock = Callable[[], datetime]


def now() -> datetime:
    """当前 UTC 时刻（freezegun 冻结后返回冻结时刻）。"""
    return datetime.now(timezone.utc)


def system_clock() -> Clock:
    """返回系统时钟（默认取时方式）。"""
    return now


def fixed_clock(moment: datetime) -> Clock:
    """返回恒定取时的时钟，用于单测精确控制。"""

    def _clock() -> datetime:
        return moment

    return _clock
