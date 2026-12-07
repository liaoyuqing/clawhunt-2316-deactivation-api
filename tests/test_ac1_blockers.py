"""AC1：有未结束报名时提交返回 409，blockers 含 ACTIVE_SIGNUPS。"""
from __future__ import annotations

from conftest import MEMBER, auth, submit_body

from app.services.blockers import StubBlockerChecker


def test_precheck_reports_active_signups_blocker(client, blocker_checker):
    """前置检查：命中未结束报名时返回 ACTIVE_SIGNUPS。"""
    blocker_checker._active_signups.add(MEMBER)
    response = client.get("/api/mini/me/deactivation/precheck", headers=auth())
    assert response.status_code == 200
    body = response.json()
    assert "ACTIVE_SIGNUPS" in body["blockers"]
    assert body["can_submit"] is False
    assert len(body["warnings"]) == 3


def test_submit_with_active_signups_returns_409_with_blocker(client, blocker_checker):
    """AC1：存在未结束报名时提交返回 409，响应带 ACTIVE_SIGNUPS。"""
    blocker_checker._active_signups.add(MEMBER)
    response = client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth())
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "conflict"
    assert "ACTIVE_SIGNUPS" in body["blockers"]


def test_submit_without_blockers_succeeds(client):
    """对照：无 blocker 时提交成功（HTTP 201）。"""
    response = client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth())
    assert response.status_code == 201
    assert response.json()["status"] == "submitted"


def test_other_blockers_are_reported(client, blocker_checker):
    """另外两类 blocker 也各自出现在 precheck 结果里。"""
    blocker_checker._open_handoffs.add(MEMBER)
    blocker_checker._company_admins.add(MEMBER)
    response = client.get("/api/mini/me/deactivation/precheck", headers=auth())
    blockers = response.json()["blockers"]
    assert "OPEN_HANDOFFS" in blockers
    assert "COMPANY_ADMIN" in blockers


def test_submit_conflict_leaves_no_request_row(client, service, blocker_checker):
    """对照：409 之后库里没有申请记录。"""
    blocker_checker._active_signups.add(MEMBER)
    client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth())
    assert service.get_status(MEMBER)["has_request"] is False
