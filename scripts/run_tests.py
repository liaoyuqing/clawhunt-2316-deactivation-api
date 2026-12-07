"""证据采集脚本：跑全量用例并归档原始输出。

用法（在仓库根目录执行）：
    python scripts/run_tests.py --out docs/evidence/pytest-run.txt

连接串从环境变量 TEST_DATABASE_URL 读取，脚本不写死任何地址与口令。
归档前会把本机绝对路径替换成占位标记，避免把本地目录写进交付物。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path


def sanitize(text: str, root: Path) -> str:
    """把本机绝对路径替换成占位标记。"""
    replacements = [
        (str(root.resolve()), "<REPO_ROOT>"),
        (sys.executable, "<PYTHON>"),
        (str(Path.home()), "<HOME>"),
    ]
    for needle, token in replacements:
        if needle:
            text = text.replace(needle, token)
    # pytest 的 metadata 行会带上 JAVA_HOME 等本机路径，整段替换掉
    text = re.sub(r"'JAVA_HOME': '[^']*'", "'JAVA_HOME': '<REDACTED>'", text)
    # 兜底：任何残留的 Windows 绝对路径都换成占位标记
    text = re.sub(r"[A-Za-z]:\\[^\s\"']*", "<LOCAL_PATH>", text)
    return text


def main() -> int:
    """执行 pytest 并把原始输出写到指定文件。"""
    parser = argparse.ArgumentParser(description="run pytest and archive the raw log")
    parser.add_argument("--out", default="docs/evidence/pytest-run.txt")
    parser.add_argument("--extra", nargs="*", default=[])
    args = parser.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent.parent

    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")
    command = [sys.executable, "-m", "pytest", "tests", "-v"] + list(args.extra)

    started = datetime.now(timezone.utc).isoformat()
    proc = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, cwd=str(root))
    finished = datetime.now(timezone.utc).isoformat()

    header = [
        "# pytest raw log",
        "# started_at: " + started,
        "# finished_at: " + finished,
        "# command: python -m pytest tests -v",
        "# exit_code: " + str(proc.returncode),
        "# python: " + sys.version.split()[0],
        "# database_url_set: " + str(bool(os.environ.get("TEST_DATABASE_URL"))),
        "# note: local absolute paths are replaced by <REPO_ROOT>/<PYTHON>/<HOME> markers",
        "",
    ]
    body = sanitize(proc.stdout or "", root)
    tail = sanitize(proc.stderr or "", root)
    text = "\n".join(header) + body + ("\n--- stderr ---\n" + tail if tail else "")
    out_path.write_text(text, encoding="utf-8")

    print("written: " + str(out_path))
    print("exit_code: " + str(proc.returncode))
    return proc.returncode


if __name__ == "__main__":
    sys.exit(main())
