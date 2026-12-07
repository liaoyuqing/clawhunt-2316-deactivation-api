"""AC3：冷静期内撤回成功，冷静期过后撤回返回 409（时间冻结测试）。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from conftest import MEMBER, auth, submit_body


def _parse(value: str) -> datetime:
    """把接口返回的 ISO 时间串解析成带时区的 datetime。"""
    moment = datetime.fromisoformat(value)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment


def test_withdraw_inside_cooling_period_succeeds(client, clock):
    """AC3：冷静期内撤回，状态变为 withdrawn。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    clock.advance_days(1)
    response = client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 200
    assert response.json()["status"] == "withdrawn"


def test_withdraw_after_cooling_period_returns_409(client, clock):
    """AC3：冷静期过后撤回返回 409。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    clock.advance_days(15)
    response = client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 409
    assert response.json()["code"] == "conflict"


def test_withdraw_one_second_after_deadline_returns_409(client, clock):
    """AC3：冷静期截止后 1 秒撤回即返回 409（边界精确到秒）。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    clock.advance_days(15)
    clock.moment = clock.moment + timedelta(seconds=1)
    response = client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 409


def test_withdraw_on_the_last_day_still_allowed(client, clock):
    """AC3：冷静期最后一天（尚未到截止时刻）仍可撤回。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    clock.advance_days(14.99)
    response = client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 200


def test_withdraw_without_request_returns_409(client):
    """对照：没有申请时撤回返回 409。"""
    response = client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 409


def test_withdraw_twice_returns_409(client, clock):
    """对照：已撤回的申请不能再次撤回。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    assert client.post("/api/mini/me/deactivation/withdraw", headers=auth()).status_code == 200
    assert client.post("/api/mini/me/deactivation/withdraw", headers=auth()).status_code == 409


def test_resubmit_after_withdraw_is_allowed(client, clock):
    """对照：撤回之后可以重新提交，并重新计算冷静期。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    assert client.post("/api/mini/me/deactivation/withdraw", headers=auth()).status_code == 200
    clock.advance_days(2)
    again = client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth())
    assert again.status_code == 201
    assert _parse(again.json()["cooling_off_until"]) == clock.moment + timedelta(days=15)


def test_duplicate_submitted_request_returns_409(client):
    """对照：已有 submitted 申请时重复提交返回 409。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    second = client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth())
    assert second.status_code == 409


def test_status_endpoint_reports_cooling_off_until(client, clock):
    """状态接口返回 cooling_off_until，等于提交时间 + 15 天。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    body = client.get("/api/mini/me/deactivation", headers=auth()).json()
    assert body["has_request"] is True
    assert body["status"] == "submitted"
    expected = clock.moment + timedelta(days=15)
    assert _parse(body["cooling_off_until"]) == expected


def test_cooling_off_uses_15_days_by_default(client, clock):
    """默认冷静期为 15 天（DEACTIVATION_COOLING_DAYS 未设置时）。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    body = client.get("/api/mini/me/deactivation", headers=auth()).json()
    span = _parse(body["cooling_off_until"]) - _parse(body["submitted_at"])
    assert span == timedelta(days=15)
