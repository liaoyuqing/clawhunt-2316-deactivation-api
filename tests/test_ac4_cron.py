"""AC4：定时任务把到期的 submitted 申请转为 processing 并发出 deactivation.ready 事件。"""
from __future__ import annotations

from conftest import MEMBER, auth, submit_body

from app.events import EVENT_READY, EVENT_SUBMITTED
from app.jobs.deactivation_cron import run_once


def test_cron_moves_due_request_to_processing_and_emits_event(client, service, publisher, clock):
    """AC4：到期后扫描把 submitted 改为 processing，并发出 deactivation.ready。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    assert publisher.names() == [EVENT_SUBMITTED]

    clock.advance_days(15)
    processed = run_once(service)
    assert len(processed) == 1
    assert processed[0]["member_id"] == MEMBER

    assert EVENT_READY in publisher.names()
    ready = publisher.of(EVENT_READY)[0]
    assert ready.payload["request_id"] == processed[0]["request_id"]
    assert ready.payload["member_id"] == MEMBER

    status = service.get_status(MEMBER)
    assert status["status"] == "processing"
    assert status["deactivation_pending"] is True


def test_cron_skips_request_before_due_time(client, service, publisher, clock):
    """对照：未到期不动，也不发 deactivation.ready。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    clock.advance_days(14)
    assert run_once(service) == []
    assert EVENT_READY not in publisher.names()
    assert service.get_status(MEMBER)["status"] == "submitted"


def test_cron_is_idempotent(client, service, publisher, clock):
    """对照：已转为 processing 的申请不会被再次处理。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    clock.advance_days(16)
    assert len(run_once(service)) == 1
    assert run_once(service) == []
    assert len(publisher.of(EVENT_READY)) == 1


def test_cron_ignores_withdrawn_request(client, service, publisher, clock):
    """对照：已撤回的申请到期后不会被转成 processing。"""
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    assert client.post("/api/mini/me/deactivation/withdraw", headers=auth()).status_code == 200
    clock.advance_days(20)
    assert run_once(service) == []
    assert EVENT_READY not in publisher.names()
    assert service.get_status(MEMBER)["status"] == "withdrawn"


def test_deactivation_flag_reflects_pending_state(client, service, clock):
    """get_deactivation_flag：处理中为 True，撤回后为 False。"""
    assert service.get_deactivation_flag(MEMBER) is False
    assert client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    assert service.get_deactivation_flag(MEMBER) is True
    assert client.post("/api/mini/me/deactivation/withdraw", headers=auth()).status_code == 200
    assert service.get_deactivation_flag(MEMBER) is False
