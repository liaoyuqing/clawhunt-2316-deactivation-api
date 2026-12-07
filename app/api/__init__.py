"""当前登录会员的解析。

S2-IAM 尚未接入时，用请求头 X-Member-Id 模拟登录会员；
接入真实 IAM 后替换 resolve_current_member 即可，路由层不变。
"""
from __future__ import annotations

from fastapi import Header


def resolve_current_member(
    x_member_id: str | None = Header(default=None, alias="X-Member-Id"),
) -> str:
    """解析当前登录会员 ID。"""
    if not x_member_id:
        raise ValueError("缺少登录态")
    return x_member_id
