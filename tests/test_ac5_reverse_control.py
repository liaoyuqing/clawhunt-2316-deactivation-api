"""AC5 补充：反向对照——证明隐私检查会变红，而不是「永远通过」。

如果扫描器与响应守卫是坏的（永远不报错），
前面的「0 条命中」就没有说服力。
本文件故意构造违规响应与违规载荷，断言检查确实会失败。
"""
from __future__ import annotations

from conftest import auth

from app.security import assert_no_forbidden_keys, find_forbidden_keys, scrub


def test_scanner_reports_nested_phone_key():
    """反向对照：嵌套的 phone 键必须被报出来。"""
    payload = {"profile": {"contact": {"phone": "13800000000"}}}
    hits = find_forbidden_keys(payload)
    assert hits == ["$.profile.contact.phone"]


def test_scanner_reports_email_in_list_item():
    """反向对照：数组元素里的 email 键同样命中。"""
    payload = {"items": [{"ok": 1}, {"email": "demo@example.invalid"}]}
    assert find_forbidden_keys(payload) != []


def test_scanner_reports_wechat_and_mobile_variants():
    """反向对照：wechat / mobile / tel 等变体都命中。"""
    for key in ("wechat", "mobile", "tel", "user_email", "contactPhone"):
        assert find_forbidden_keys({key: "v"}) != [], key


def test_assert_no_forbidden_keys_raises_on_violation():
    """反向对照：断言函数在违规时抛错。"""
    try:
        assert_no_forbidden_keys({"wechat": "wx-demo"})
    except AssertionError as exc:
        assert "wechat" in str(exc)
    else:
        raise AssertionError("违规载荷本应触发 AssertionError")


def test_scrub_removes_violations_but_keeps_business_fields():
    """反向对照：清洗器只删违规键，不动业务键。"""
    cleaned = scrub({"member_id": "m-1", "email": "a@example.invalid", "nested": {"wechat": "wx", "status": "ok"}})
    assert cleaned["member_id"] == "m-1"
    assert "email" not in cleaned
    assert cleaned["nested"]["status"] == "ok"
    assert "wechat" not in cleaned["nested"]


def test_response_guard_redacts_leaked_field_in_real_route(client):
    """反向对照：真实路由里故意返回个人信息键，守卫必须把它清掉。"""
    app = client.app

    @app.get("/_reverse_control/leak")
    def leak():
        """故意泄露个人信息键，用于验证守卫生效。"""
        return {"ok": 1, "email": "demo@example.invalid", "deep": {"phone": "13800000000"}}

    response = client.get("/_reverse_control/leak")
    assert response.status_code == 200
    payload = response.json()
    assert find_forbidden_keys(payload) == []
    assert payload["ok"] == 1
    assert payload["deep"] == {}


def test_scrub_is_idempotent(client):
    """对照：清洗是幂等的，多次清洗结果一致。"""
    app = client.app

    @app.get("/_reverse_control/idempotent")
    def leaky():
        """故意泄露后被清洗。"""
        return {"wechat": "wx", "n": 1}

    first = client.get("/_reverse_control/idempotent").json()
    second = scrub(first)
    assert first == second


def test_valid_login_state_has_no_leak_marker(client):
    """对照：正常响应不带守卫标记头，说明没有触发清洗。"""
    response = client.get("/api/mini/me/deactivation/precheck", headers=auth())
    assert response.status_code == 200
    assert "x-privacy-guard" not in response.headers
