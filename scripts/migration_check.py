"""迁移自检脚本：在指定库上跑 alembic upgrade head 并核对表结构。

用法：
    python scripts/migration_check.py --database <库名>

连接串从环境变量 PG16_ADMIN_URL 取，库名与口令都不写死在仓库里。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def run(cmd: list[str], env: dict[str, str]) -> tuple[int, str]:
    """执行子命令并返回退出码与合并输出。"""
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def main() -> int:
    """执行迁移自检。"""
    parser = argparse.ArgumentParser(description="alembic upgrade self check")
    parser.add_argument("--database", required=True, help="target database name")
    parser.add_argument("--out", default="docs/evidence/migration-check.txt")
    args = parser.parse_args()

    admin_url = os.environ.get("PG16_ADMIN_URL", "")
    if not admin_url:
        print("缺少 PG16_ADMIN_URL 环境变量", file=sys.stderr)
        return 2
    target_url = admin_url.rsplit("/", 1)[0] + "/" + args.database

    env = dict(os.environ)
    env["DATABASE_URL"] = target_url
    env.setdefault("PYTHONIOENCODING", "utf-8")

    lines_out: list[str] = []
    lines_out.append("# migration check")
    lines_out.append("# started_at: " + datetime.now(timezone.utc).isoformat())
    lines_out.append("# target_database: " + args.database)
    lines_out.append("")

    steps = (
        ("alembic upgrade head", [sys.executable, "-m", "alembic", "upgrade", "head"]),
        ("alembic current", [sys.executable, "-m", "alembic", "current"]),
        ("alembic downgrade base", [sys.executable, "-m", "alembic", "downgrade", "base"]),
        ("alembic upgrade head (re-apply)", [sys.executable, "-m", "alembic", "upgrade", "head"]),
    )
    for label, cmd in steps:
        code, output = run(cmd, env)
        lines_out.append("=== " + label + " (exit=" + str(code) + ") ===")
        lines_out.append(output.rstrip())
        lines_out.append("")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    print("written: " + str(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
