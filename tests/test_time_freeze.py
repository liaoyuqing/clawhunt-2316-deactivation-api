"""时间冻结用例：用 freezegun 冻结系统时钟，验证冷静期与到期扫描。

本文件走的是生产默认取时路径（datetime.now），用 freezegun 冻结；
tests/test_ac3_cooling_window.py 与 tests/test_ac4_cron.py 走注入固定时钟的路径。
两条路径都覆盖「时间冻结」这一验收要求。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from freezegun import freeze_time

from conftest import MEMBER, auth, submit_body

from app import clock as clock_module
from app.events import EVENT_READY
from app.jobs.deactivation_cron import run_once

FROZEN = "2026-05-20 09:30:00+00:00"
FROZEN_MOMENT = datetime(2026, 5, 20, 9, 30, tzinfo=timezone.utc)


@freeze_time(FROZEN)
def test_frozen_clock_controls_cooling_off_window(system_client, system_service):
    """冻结系统时钟后，冷静期截止时间等于冻结时刻 + 15 天。"""
    assert system_client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    body = system_client.get("/api/mini/me/deactivation", headers=auth()).json()
    expected = FROZEN_MOMENT + timedelta(days=15)
    assert datetime.fromisoformat(body["cooling_off_until"]) == expected


@freeze_time(FROZEN)
def test_frozen_clock_allows_withdraw_inside_window(system_client):
    """冻结时刻处于冷静期内，撤回成功。"""
    assert system_client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    with freeze_time("2026-05-25 09:30:00+00:00"):
        response = system_client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 200


@freeze_time(FROZEN)
def test_frozen_clock_blocks_withdraw_after_window(system_client):
    """冻结到冷静期之后，撤回返回 409。"""
    assert system_client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    with freeze_time("2026-06-05 09:30:00+00:00"):
        response = system_client.post("/api/mini/me/deactivation/withdraw", headers=auth())
    assert response.status_code == 409


@freeze_time(FROZEN)
def test_frozen_clock_drives_cron_scan(system_client, system_service, publisher):
    """冻结到到期时刻后，定时扫描把申请转为 processing 并发 deactivation.ready。"""
    assert system_client.post("/api/mini/me/deactivation", json=submit_body(), headers=auth()).status_code == 201
    with freeze_time("2026-06-05 10:00:00+00:00"):
        processed = run_once(system_service)
    assert len(processed) == 1
    assert EVENT_READY in publisher.names()
    assert system_service.get_status(MEMBER)["status"] == "processing"


@freeze_time(FROZEN)
def test_clock_module_now_follows_freezegun():
    """对照：app.clock.now() 在 freezegun 下返回冻结时刻。"""
    assert clock_module.now() == FROZEN_MOMENT
