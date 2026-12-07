"""注销前置条件检查。

三类 blocker 依赖其它工单（S2-IAM、S2-CRM 及活动/咨询模块），
本单按统一约定先用接口桩实现，接入点见 README 的「对接点」一节。
"""
from __future__ import annotations

from typing import Iterable, Protocol

BLOCKER_ACTIVE_SIGNUPS = "ACTIVE_SIGNUPS"
BLOCKER_OPEN_HANDOFFS = "OPEN_HANDOFFS"
BLOCKER_COMPANY_ADMIN = "COMPANY_ADMIN"

ALL_BLOCKERS = (BLOCKER_ACTIVE_SIGNUPS, BLOCKER_OPEN_HANDOFFS, BLOCKER_COMPANY_ADMIN)


class BlockerChecker(Protocol):
    """前置条件检查接口。"""

    def collect(self, member_id: str) -> list[str]:
        """返回该会员命中的 blocker 编码列表。"""


class StubBlockerChecker:
    """桩实现：按预设集合判定三类 blocker。

    - active_signups：存在未结束报名的会员
    - open_handoffs：存在未关闭人工咨询的会员
    - company_admins：会员企业管理员（需先在工作台移交）
    """

    def __init__(
        self,
        active_signups: Iterable[str] = (),
        open_handoffs: Iterable[str] = (),
        company_admins: Iterable[str] = (),
    ) -> None:
        self._active_signups = set(active_signups)
        self._open_handoffs = set(open_handoffs)
        self._company_admins = set(company_admins)

    def collect(self, member_id: str) -> list[str]:
        hits: list[str] = []
        if member_id in self._active_signups:
            hits.append(BLOCKER_ACTIVE_SIGNUPS)
        if member_id in self._open_handoffs:
            hits.append(BLOCKER_OPEN_HANDOFFS)
        if member_id in self._company_admins:
            hits.append(BLOCKER_COMPANY_ADMIN)
        return hits


class NullBlockerChecker:
    """永远没有 blocker 的实现（活动/咨询模块接入前的临时行为）。"""

    def collect(self, member_id: str) -> list[str]:
        return []
