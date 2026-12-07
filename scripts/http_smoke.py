"""真实 HTTP 冒烟取证：起一个 uvicorn 服务，用 HTTP 客户端打一遍接口。

用法：
    python scripts/http_smoke.py --out docs/evidence/http-smoke.log

与 TestClient 不同，这里走真实 TCP + 真实 uvicorn，
证明接口在真实 HTTP 服务下行为一致。
"""
from __future__ import annotations

import argparse
import os
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from sqlalchemy import create_engine, text

from app.models import Base


def free_port() -> int:
    """找一个空闲端口。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    """执行冒烟并写日志。"""
    parser = argparse.ArgumentParser(description="real HTTP smoke test")
    parser.add_argument("--out", default="docs/evidence/http-smoke.log")
    args = parser.parse_args()

    db_url = os.environ.get("TEST_DATABASE_URL", "")
    if not db_url:
        print("缺少 TEST_DATABASE_URL 环境变量", file=sys.stderr)
        return 2

    engine = create_engine(db_url, future=True, pool_pre_ping=True)
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS account_deactivation_requests"))
        Base.metadata.create_all(conn)

    port = free_port()
    env = dict(os.environ)
    env["DATABASE_URL"] = db_url
    env["PYTHONIOENCODING"] = "utf-8"

    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:build_default_app", "--factory", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    import httpx

    base = "http://127.0.0.1:" + str(port)
    lines_out: list[str] = []
    lines_out.append("# real HTTP smoke test")
    lines_out.append("# started_at: " + datetime.now(timezone.utc).isoformat())
    lines_out.append("# transport: real TCP + uvicorn + httpx")
    lines_out.append("")

    try:
        deadline = time.time() + 30
        ready = False
        while time.time() < deadline:
            try:
                probe = httpx.get(base + "/healthz", timeout=2.0)
                if probe.status_code == 200:
                    ready = True
                    break
            except Exception:
                time.sleep(0.5)
        if not ready:
            lines_out.append("server did not become ready")
            out_path = Path(args.out)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
            return 1

        headers = {"X-Member-Id": "m-smoke"}
        steps = [
            ("healthz", "GET", "/healthz", None),
            ("precheck", "GET", "/api/mini/me/deactivation/precheck", None),
            ("status_empty", "GET", "/api/mini/me/deactivation", None),
            ("submit_wrong_confirm_text", "POST", "/api/mini/me/deactivation", {"reason": "NO_LONGER_NEEDED", "confirm_text": "bad", "code": "c"}),
            ("submit_unknown_code", "POST", "/api/mini/me/deactivation", {"reason": "NO_LONGER_NEEDED", "confirm_text": "确认注销", "code": "unknown"}),
        ]
        for name, method, path, payload in steps:
            if method == "GET":
                response = httpx.get(base + path, headers=headers, timeout=10.0)
            else:
                response = httpx.post(base + path, headers=headers, json=payload, timeout=10.0)
            lines_out.append("=== " + name + " ===")
            lines_out.append("request: " + method + " " + path)
            lines_out.append("status_code: " + str(response.status_code))
            lines_out.append("body: " + response.text)
            lines_out.append("")

        lines_out.append("=== summary ===")
        lines_out.append("steps: " + str(len(steps)))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines_out) + "\n", encoding="utf-8")
    print("written: " + str(out_path))
    return 0


if __name__ == "__main__":
    sys.exit(main())
