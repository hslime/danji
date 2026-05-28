#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""로컬 웹 Finder/운영 관리 실행 스크립트."""

from __future__ import annotations

import argparse
import importlib
import os
import sys
import threading
import time
import webbrowser
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import uvicorn


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="APT 로컬 웹 Finder/운영 실행")
    parser.add_argument("--host", default="127.0.0.1", help="기본값: 127.0.0.1")
    parser.add_argument("--port", type=int, default=8000, help="기본값: 8000")
    parser.add_argument("--db-path", default="data/apt.db")
    parser.add_argument("--reports-dir", default="reports")
    parser.add_argument("--job-logs-dir", default="data/jobs")
    parser.add_argument(
        "--init-complexes-if-empty",
        action="store_true",
        help="complexes 데이터가 비어 있으면 시작 전에 1회 자동 초기화",
    )
    parser.add_argument(
        "--init-complexes-min-transactions",
        type=int,
        default=5,
        help="자동 초기화 시 단지 최소 거래건수 기준 (기본값: 5)",
    )
    parser.add_argument(
        "--open-browser",
        action=argparse.BooleanOptionalAction,
        default=True,
        help="서버 시작 시 웹 페이지 자동 열기 (기본값: 켜짐)",
    )
    parser.add_argument(
        "--open-path",
        default="/map",
        help="자동으로 열 경로 (기본값: /map)",
    )
    parser.add_argument(
        "--open-timeout-sec",
        type=float,
        default=15.0,
        help="자동 열기 전 서버 준비 대기 시간(초, 기본값: 15)",
    )
    parser.add_argument("--reload", action="store_true")
    return parser.parse_args()


def _to_browser_host(host: str) -> str:
    normalized = (host or "").strip()
    if normalized in {"", "0.0.0.0", "::", "[::]"}:
        return "127.0.0.1"
    return normalized


def _wait_until_server_ready(health_url: str, timeout_sec: float) -> bool:
    deadline = time.time() + max(1.0, timeout_sec)
    while time.time() < deadline:
        try:
            with urlopen(health_url, timeout=1.5) as resp:
                if 200 <= int(resp.status) < 500:
                    return True
        except (URLError, TimeoutError, OSError):
            time.sleep(0.25)
    return False


def _spawn_browser_open(host: str, port: int, path: str, timeout_sec: float) -> None:
    browser_host = _to_browser_host(host)
    normalized_path = path if path.startswith("/") else f"/{path}"
    base_url = f"http://{browser_host}:{port}"
    target_url = f"{base_url}{normalized_path}"
    health_url = f"{base_url}/health"

    def _open_when_ready() -> None:
        if _wait_until_server_ready(health_url, timeout_sec):
            webbrowser.open(target_url, new=2)
        else:
            print(f"[WARN] Browser auto-open skipped (server readiness timeout): {target_url}")

    threading.Thread(target=_open_when_ready, daemon=True).start()


def _should_auto_open_browser(args: argparse.Namespace) -> bool:
    if not args.open_browser:
        return False
    if os.getenv("CI"):
        return False
    if args.reload and os.getenv("APT_WEB_OPEN_BROWSER_ON_RELOAD", "0") != "1":
        return False
    if sys.platform != "win32":
        has_gui = bool(os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"))
        if not has_gui:
            return False
    return True


def main() -> None:
    args = parse_args()

    project_root = Path(__file__).resolve().parent.parent
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))

    os.environ["APT_WEB_DB_PATH"] = args.db_path
    os.environ["APT_WEB_REPORTS_DIR"] = args.reports_dir
    os.environ["APT_WEB_JOB_LOGS_DIR"] = args.job_logs_dir

    if args.init_complexes_if_empty:
        complexes_mod = importlib.import_module("src.complexes")
        data_service_mod = importlib.import_module("src.web.data_service")
        init_complexes = complexes_mod.init_complexes
        has_complexes_data = data_service_mod.has_complexes_data

        if has_complexes_data(args.db_path):
            print("[INFO] complexes 데이터가 이미 있어 자동 초기화를 건너뜁니다.")
        else:
            print("[INFO] complexes 데이터가 비어 있어 자동 초기화를 시도합니다...")
            result = init_complexes(args.db_path, min_transactions=args.init_complexes_min_transactions)
            if result.get("success") is False:
                print(f"[WARN] complexes 자동 초기화 실패: {result.get('error', 'unknown error')}")
            else:
                print(
                    "[INFO] complexes 자동 초기화 완료: "
                    f"total={result.get('total', 0)} inserted={result.get('inserted', 0)} "
                    f"updated={result.get('updated', 0)} failed={result.get('failed', 0)}"
                )

    if _should_auto_open_browser(args):
        _spawn_browser_open(args.host, args.port, args.open_path, args.open_timeout_sec)

    uvicorn.run(
        "src.web.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )


if __name__ == "__main__":
    main()
