"""AC5：4 个接口响应递归检查不含 phone、email、wechat 键。"""
from __future__ import annotations

import json

from conftest import MEMBER, auth, submit_body

from app.security import assert_no_forbidden_keys, find_forbidden_keys


def _assert_clean(payload: object) -> None:
    """递归断言载荷里没有个人信息键。"""
    assert_no_forbidden_keys(payload)


def test_precheck_response_has_no_forbidden_keys(client):
    """接口1：前置检查响应不含禁止键。"""
    response = client.get("/api/mini/me/deactivation/precheck", headers=auth())
    assert response.status_code == 200
    _assert_clean(response.json())


def test_submit_response_has_no_forbidden_keys(client):
    """接口2：提交响应不含禁止键。"""
    response = client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth())
    assert response.status_code == 201
    _assert_clean(response.json())


def test_withdraw_response_has_no_forbidden_keys(client):
    """接口3：撤回响应不含禁止键。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    response = client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 200
    _assert_clean(response.json())


def test_status_response_has_no_forbidden_keys(client):
    """接口4：状态响应不含禁止键。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    response = client.get("/api/mini/me/deactivation", headers=auth())
    assert response.status_code == 200
    _assert_clean(response.json())


def test_error_responses_have_no_forbidden_keys(client):
    """错误响应（403/409/422）同样不含禁止键。"""
    conflict = client.post("/api/mini/me/deactivation", json=submit_body(confirm_text="x"), headers=auth())
    _assert_clean(conflict.json())
    mismatch = client.post("/api/mini/me/deactivation", json=submit_body(code="code-other"), headers=auth())
    _assert_clean(mismatch.json())


def test_raw_response_bodies_have_no_forbidden_key_names(client):
    """原始 JSON 文本里也不出现 phone/email/wechat 键名。"""
    responses = [
        client.get("/api/mini/me/deactivation/precheck", headers=auth()),
        client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()),
        client.post("/api/mini/me/deactivation/withdraw", headers=auth()),
        client.get("/api/mini/me/deactivation", headers=auth()),
    ]
    for response in responses:
        text = response.text.lower()
        for banned in ("phone", "email", "wechat", "openid", "unionid"):
            assert banned not in text, "响应中出现禁止键名: " + banned


def test_nested_forbidden_keys_are_detected_by_scanner():
    """反向对照：扫描器确实能抓到嵌套里的个人信息键（否则上条断言没有意义）。"""
    payload = {"data": {"user": {"profile": {"phone_number": "13800000000"}}}}
    hits = find_forbidden_keys(payload)
    assert hits, "扫描器应当识别嵌套的 phone 键"


def test_nested_forbidden_keys_are_scrubbed_by_response_guard(client):
    """反向对照：隐私守卫会把嵌套的个人信息键清掉。"""
    app = client.app

    @app.get("/_probe/leak")
    def leak():
        """故意返回带个人信息键的响应，用于验证守卫生效。"""
        return {"outer": {"email": "demo@example.invalid", "ok": 1}}

    response = client.get("/_probe/leak")
    assert response.status_code == 200
    assert find_forbidden_keys(response.json()) == []
    assert response.json()["outer"]["ok"] == 1


def test_scanner_flags_openid_key():
    """反向对照：openid 同样属于禁止键。"""
    assert find_forbidden_keys({"member": {"openid": "o-1"}}) != []
