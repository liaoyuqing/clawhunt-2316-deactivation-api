"""微信 wx.login code 换取 openid 的接口桩。

真实实现需要调用微信开放接口并携带 AppID/AppSecret（配置只从环境变量读取）。
本单按需求交付桩实现，接口保持与真实实现一致，接入点见 README。
"""
from __future__ import annotations

from typing import Mapping, Protocol


class WechatCodeError(Exception):
    """code 换取失败（无效 code、接口异常等）。"""


class CodeExchangeClient(Protocol):
    """code 换取接口。"""

    def exchange_openid(self, code: str) -> str:
        """用 wx.login code 换取 openid；失败抛 WechatCodeError。"""


class StubCodeExchangeClient:
    """桩实现：按 code 到 openid 的映射表返回结果。

    映射表之外的 code 一律视为无效并抛 WechatCodeError，
    这样单测能同时覆盖「换到别的账号」与「code 无效」两条分支。
    """

    def __init__(self, code_to_openid: Mapping[str, str] | None = None) -> None:
        self._map: dict[str, str] = dict(code_to_openid or {})

    def register(self, code: str, openid: str) -> None:
        """登记一个 code 的换取结果。"""
        self._map[code] = openid

    def exchange_openid(self, code: str) -> str:
        try:
            return self._map[code]
        except KeyError:
            raise WechatCodeError("wx.login code 无效或已过期") from None


class HttpCodeExchangeClient:
    """真实微信接口实现骨架（默认不启用）。

    需要配置环境变量 WX_APP_ID / WX_APP_SECRET 后由部署方显式启用；
    仓库默认走 StubCodeExchangeClient，避免测试依赖外网。
    """

    def __init__(self, app_id: str, app_secret: str, endpoint: str = "") -> None:
        self._app_id = app_id
        self._app_secret = app_secret
        self._endpoint = endpoint

    def exchange_openid(self, code: str) -> str:
        raise WechatCodeError("真实微信 code 换取需在部署环境启用 HttpCodeExchangeClient")
