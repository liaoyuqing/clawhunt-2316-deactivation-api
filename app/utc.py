"""UTC 归一化辅助。

数据库里的 timestamptz 取回来会带着会话时区偏移，
接口统一转成 UTC 再返回，避免同一份响应里出现两种时区写法。
"""
from __future__ import annotations

from datetime import datetime, timezone


def to_utc(moment: datetime | None) -> datetime | None:
    """把带时区的 datetime 归一化到 UTC；naive 视为已是 UTC。"""
    if moment is None:
        return None
    if moment.tzinfo is None:
        return moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc)
