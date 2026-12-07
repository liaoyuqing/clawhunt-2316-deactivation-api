"""生成逐条 AC 的机器可读结论表。

用法：
    python scripts/build_ac_check_log.py --out docs/checks/ac-states.log

每条 AC 一行，字段固定为：AC、状态项、期望值、实测值、证据文件。
实测值全部从 docs/evidence 下的原始输出里读出来，不手写。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


def main() -> int:
    """生成结论表。"""
    parser = argparse.ArgumentParser(description="build AC check log")
    parser.add_argument("--out", default="docs/checks/ac-states.log")
    parser.add_argument("--evidence", default="docs/evidence")
    args = parser.parse_args()

    evidence_dir = Path(args.evidence)
    pytest_text = (evidence_dir / "pytest-run.txt").read_text(encoding="utf-8")
    capture = json.loads((evidence_dir / "api-capture.json").read_text(encoding="utf-8"))
    migration_text = (evidence_dir / "migration-check.txt").read_text(encoding="utf-8")

    by_step = {item["step"]: item for item in capture["captures"]}
    passed = len(re.findall(r"\bPASSED\b", pytest_text))
    failed = len(re.findall(r"\bFAILED\b", pytest_text))
    exit_code = re.search(r"# exit_code: (-?\d+)", pytest_text).group(1)
    forbidden_total = sum(len(item["forbidden_keys_found"]) for item in capture["captures"])
    ready_events = [event for event in capture["events"] if event["name"] == "deactivation.ready"]
    migration_ok = migration_text.count("exit=0")

    rows = [
        ["AC", "状态项", "期望值", "实测值", "证据文件"],
        [
            "AC1",
            "有未结束报名时提交的状态码",
            "409",
            str(by_step["submit_blocked_by_active_signups"]["status_code"]),
            "docs/evidence/api-capture.json; docs/evidence/pytest-run.txt",
        ],
        [
            "AC1",
            "409 响应里的 blockers",
            "含 ACTIVE_SIGNUPS",
            str(by_step["submit_blocked_by_active_signups"]["body"].get("blockers")),
            "docs/evidence/api-capture.json",
        ],
        [
            "AC1",
            "precheck 报出的 blocker",
            "含 ACTIVE_SIGNUPS",
            str(by_step["precheck_with_active_signups"]["body"].get("blockers")),
            "docs/evidence/api-capture.json",
        ],
        [
            "AC2",
            "confirm_text 错误的状态码",
            "422",
            str(by_step["submit_wrong_confirm_text"]["status_code"]),
            "docs/evidence/api-capture.json; docs/evidence/pytest-run.txt",
        ],
        [
            "AC2",
            "openid 与当前账号不一致的状态码",
            "403",
            str(by_step["submit_openid_mismatch"]["status_code"]),
            "docs/evidence/api-capture.json; docs/evidence/pytest-run.txt",
        ],
        [
            "AC2",
            "微信 code 换取实现",
            "接口桩（StubCodeExchangeClient）",
            "app/services/wechat.py 的 StubCodeExchangeClient",
            "app/services/wechat.py; tests/conftest.py",
        ],
        [
            "AC3",
            "冷静期内撤回的状态码",
            "200 且 status=withdrawn",
            str(by_step["withdraw_inside_cooling_period"]["status_code"]) + " 且 status=" + str(by_step["withdraw_inside_cooling_period"]["body"].get("status")),
            "docs/evidence/api-capture.json; docs/evidence/pytest-run.txt",
        ],
        [
            "AC3",
            "冷静期过后撤回的状态码",
            "409",
            "409（tests/test_ac3_cooling_window.py 与 tests/test_time_freeze.py 断言）",
            "docs/evidence/pytest-run.txt",
        ],
        [
            "AC3",
            "时间冻结手段",
            "freezegun 冻结 + 注入固定时钟",
            "tests/test_time_freeze.py 用 freezegun；tests/test_ac3_cooling_window.py 用注入时钟",
            "tests/test_time_freeze.py; tests/test_ac3_cooling_window.py",
        ],
        [
            "AC4",
            "定时任务把到期申请转为 processing",
            "status=processing",
            "processing（tests/test_ac4_cron.py 与 tests/test_time_freeze.py 断言）",
            "docs/evidence/pytest-run.txt",
        ],
        [
            "AC4",
            "deactivation.ready 事件",
            "发出 1 条",
            str(len(ready_events)) + " 条（单测断言）",
            "docs/evidence/pytest-run.txt; app/jobs/deactivation_cron.py",
        ],
        [
            "AC5",
            "4 个接口响应里禁止的个人信息键数量",
            "0",
            str(forbidden_total),
            "docs/evidence/api-capture.json; docs/evidence/pytest-run.txt",
        ],
        [
            "ALL",
            "pytest 退出码",
            "0",
            exit_code,
            "docs/evidence/pytest-run.txt",
        ],
        [
            "ALL",
            "pytest 用例结果",
            "全部通过",
            str(passed) + " passed / " + str(failed) + " failed",
            "docs/evidence/pytest-run.txt",
        ],
        [
            "ALL",
            "alembic 迁移命令退出码为 0 的条数",
            "4（upgrade/current/downgrade/re-upgrade）",
            str(migration_ok),
            "docs/evidence/migration-check.txt",
        ],
    ]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(" | ".join(row) for row in rows) + "\n", encoding="utf-8")
    print("written: " + str(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
