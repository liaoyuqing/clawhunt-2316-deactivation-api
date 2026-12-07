"""响应隐私守卫。

账号注销相关接口的响应不得出现手机号、邮箱、微信号等个人信息键。
这里给出递归扫描器与响应清洗器：扫描器供单元测试使用，清洗器作为兜底挂在响应类上。
"""
from __future__ import annotations

import re
from typing import Any

# 禁止出现在接口响应里的键名（按下划线/驼峰分词后逐词匹配）。
FORBIDDEN_KEY_TOKENS: frozenset[str] = frozenset(
    {
        "phone",
        "mobile",
        "tel",
        "email",
        "mail",
        "wechat",
        "openid",
        "unionid",
    }
)

# 驼峰转下划线：contactPhone -> contact_Phone（先切分再统一小写）
_CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def _key_tokens(key: str) -> set[str]:
    """把键名拆成小写词元：既支持 snake_case，也支持 camelCase。"""
    raw = str(key)
    normalized = _CAMEL_RE.sub("_", raw)
    parts = {piece.lower() for piece in normalized.replace("-", "_").split("_") if piece}
    parts.add(raw.lower())
    return parts


def find_forbidden_keys(payload: Any, path: str = "$") -> list[str]:
    """递归扫描 payload，返回所有命中禁止键名的位置。"""
    hits: list[str] = []
    if isinstance(payload, dict):
        for key, value in payload.items():
            child = path + "." + str(key)
            if _key_tokens(key) & FORBIDDEN_KEY_TOKENS:
                hits.append(child)
            hits.extend(find_forbidden_keys(value, child))
    elif isinstance(payload, (list, tuple, set)):
        for index, item in enumerate(payload):
            hits.extend(find_forbidden_keys(item, path + "[" + str(index) + "]"))
    return hits


def assert_no_forbidden_keys(payload: Any) -> None:
    """命中禁止键名时抛 AssertionError，供单元测试断言。"""
    hits = find_forbidden_keys(payload)
    if hits:
        raise AssertionError("响应包含禁止的个人信息键: " + ", ".join(hits))


def scrub(payload: Any) -> Any:
    """兜底清洗：递归去掉禁止键名，保证任何路径都不泄露。"""
    if isinstance(payload, dict):
        cleaned: dict[str, Any] = {}
        for key, value in payload.items():
            if _key_tokens(key) & FORBIDDEN_KEY_TOKENS:
                continue
            cleaned[str(key)] = scrub(value)
        return cleaned
    if isinstance(payload, (list, tuple)):
        return [scrub(item) for item in payload]
    if isinstance(payload, set):
        return [scrub(item) for item in payload]
    return payload
