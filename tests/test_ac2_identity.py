"""AC2：confirm_text 错误返回 422；openid 不一致返回 403（微信接口用桩）。"""
from __future__ import annotations

from conftest import MEMBER, auth, submit_body


def test_wrong_confirm_text_returns_422(client):
    """AC2：confirm_text 不等于「确认注销」时返回 422。"""
    response = client.post("/api/mini/me/deactivation", json=submit_body(confirm_text="注销"), headers=auth())
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid_request"
    assert body["field"] == "confirm_text"


def test_empty_confirm_text_returns_422(client):
    """AC2：confirm_text 为空同样返回 422。"""
    response = client.post("/api/mini/me/deactivation", json=submit_body(confirm_text=""), headers=auth())
    assert response.status_code == 422


def test_openid_mismatch_returns_403(client):
    """AC2：code 换到的 openid 与当前账号不一致时返回 403。"""
    response = client.post("/api/mini/me/deactivation", json=submit_body(code="code-other"), headers=auth())
    assert response.status_code == 403
    body = response.json()
    assert body["code"] == "identity_mismatch"


def test_unknown_code_returns_422(client):
    """对照：桩返回无效 code 时按参数错误处理（422），不写入申请。"""
    response = client.post("/api/mini/me/deactivation", json=submit_body(code="code-unknown"), headers=auth())
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "invalid_request"
    assert body["field"] == "code"


def test_own_code_is_accepted(client):
    """对照：code 换到自己的 openid 时提交成功。"""
    response = client.post("/api/mini/me/deactivation", json=submit_body(code="code-own"), headers=auth())
    assert response.status_code == 201


def test_identity_check_precedes_blocker_check(client, blocker_checker):
    """顺序：身份校验先于 blocker 校验，避免用他人 code 试探会员状态。"""
    blocker_checker._active_signups.add(MEMBER)
    response = client.post("/api/mini/me/deactivation", json=submit_body(code="code-other"), headers=auth())
    assert response.status_code == 403


def test_missing_reason_is_rejected_by_schema(client):
    """对照：缺字段由 Pydantic 拦截，返回 422。"""
    payload = submit_body()
    payload.pop("reason")
    response = client.post("/api/mini/me/deactivation", json=payload, headers=auth())
    assert response.status_code == 422
