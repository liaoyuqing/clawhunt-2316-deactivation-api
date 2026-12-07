"""生成 AC 状态总览图（真实 PNG）。

用法：
    python scripts/render_ac_overview.py --out docs/evidence/ac-overview.png

图里只放本仓库跑出来的真实数字：用例数、AC 结论与接口状态码。
数据来源是 docs/evidence 下的原始日志，不手写。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path


def parse_pytest(path: Path) -> dict[str, object]:
    """从 pytest 原始日志里读出用例数与通过数。"""
    text = path.read_text(encoding="utf-8")
    passed = len(re.findall(r"\bPASSED\b", text))
    failed = len(re.findall(r"\bFAILED\b", text))
    exit_code = None
    match = re.search(r"# exit_code: (-?\d+)", text)
    if match:
        exit_code = int(match.group(1))
    return {"passed": passed, "failed": failed, "exit_code": exit_code}


def parse_captures(path: Path) -> list[dict[str, object]]:
    """从接口取证 JSON 里读出每一步的状态码。"""
    data = json.loads(path.read_text(encoding="utf-8"))
    return [
        {"step": item["step"], "status": item["status_code"], "forbidden": len(item["forbidden_keys_found"])}
        for item in data["captures"]
    ]


def main() -> int:
    """渲染 PNG。"""
    parser = argparse.ArgumentParser(description="render AC overview PNG")
    parser.add_argument("--out", default="docs/evidence/ac-overview.png")
    parser.add_argument("--evidence", default="docs/evidence")
    args = parser.parse_args()

    evidence_dir = Path(args.evidence)
    stats = parse_pytest(evidence_dir / "pytest-run.txt")
    captures = parse_captures(evidence_dir / "api-capture.json")

    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 2, figsize=(13, 6.2), dpi=110)
    fig.patch.set_facecolor("white")

    # 左图：接口状态码
    ax = axes[0]
    labels = [str(item["step"]) for item in captures]
    codes = [int(item["status"]) for item in captures]
    colors = ["#2f7d32" if code < 300 else ("#c62828" if code in (403, 409, 422) else "#ef6c00") for code in codes]
    bars = ax.barh(range(len(labels)), codes, color=colors)
    ax.set_yticks(range(len(labels)))
    ax.set_yticklabels(labels, fontsize=8)
    ax.invert_yaxis()
    ax.set_xlabel("HTTP status code", fontsize=10)
    ax.set_title("Captured API responses (real requests)", fontsize=11)
    ax.set_xlim(0, 460)
    for bar, code in zip(bars, codes):
        ax.text(bar.get_width() + 6, bar.get_y() + bar.get_height() / 2, str(code), va="center", fontsize=9)
    ax.grid(axis="x", alpha=0.25)

    # 右图：用例统计
    ax2 = axes[1]
    ax2.axis("off")
    passed = int(stats["passed"])
    failed = int(stats["failed"])
    ax2.bar([0], [passed], color="#2f7d32", width=0.5, label="passed")
    ax2.bar([0], [failed], bottom=[passed], color="#c62828", width=0.5, label="failed")
    ax2.set_xlim(-1, 1)
    ax2.set_ylim(0, max(passed + failed, 1) * 1.25)
    ax2.set_xticks([])
    ax2.set_title("pytest result on PostgreSQL 16", fontsize=11)
    ax2.text(0, passed / 2, str(passed) + " passed", ha="center", va="center", color="white", fontsize=14, fontweight="bold")
    if failed:
        ax2.text(0, passed + failed / 2, str(failed) + " failed", ha="center", va="center", color="white", fontsize=12)
    ax2.text(0, max(passed + failed, 1) * 1.12, "exit_code = " + str(stats["exit_code"]), ha="center", fontsize=11)
    ax2.legend(loc="lower right", fontsize=9)

    forbidden_total = sum(int(item["forbidden"]) for item in captures)
    ax2.text(0, max(passed + failed, 1) * 1.05, "forbidden personal-data keys in responses: " + str(forbidden_total), ha="center", fontsize=9)

    fig.suptitle("Account deactivation API - acceptance criteria evidence", fontsize=13)
    fig.tight_layout(rect=(0, 0, 1, 0.95))

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, facecolor="white")
    print("written: " + str(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
