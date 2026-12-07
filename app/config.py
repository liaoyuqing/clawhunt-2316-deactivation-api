"""运行配置：全部来自环境变量，不在代码里写死任何地址或口令。"""
from __future__ import annotations

import os
from dataclasses import dataclass

DEFAULT_COOLING_DAYS = 15


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    return int(raw)


@dataclass(frozen=True)
class Settings:
    """单据配置快照。"""

    database_url: str = ""
    redis_url: str = ""
    wx_app_id: str = ""
    wx_app_secret: str = ""
    deactivation_cooling_days: int = DEFAULT_COOLING_DAYS
    deactivation_cron_owner: str = "system:deactivation-cron"
    event_channel_prefix: str = "member-space.events"


def load_settings() -> Settings:
    """从环境变量读取配置；未设置的项使用安全默认值。"""
    return Settings(
        database_url=os.environ.get("DATABASE_URL", ""),
        redis_url=os.environ.get("REDIS_URL", ""),
        wx_app_id=os.environ.get("WX_APP_ID", ""),
        wx_app_secret=os.environ.get("WX_APP_SECRET", ""),
        deactivation_cooling_days=_env_int("DEACTIVATION_COOLING_DAYS", DEFAULT_COOLING_DAYS),
        deactivation_cron_owner=os.environ.get("DEACTIVATION_CRON_OWNER", "system:deactivation-cron"),
        event_channel_prefix=os.environ.get("EVENT_CHANNEL_PREFIX", "member-space.events"),
    )
