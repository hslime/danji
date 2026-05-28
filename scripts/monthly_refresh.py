#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
월간 갱신 스크립트.

- 지난달 1개월 + 최근 N개월 재수집(batch-ingest)
- 같은 범위를 aggregate
- 같은 범위 no_data 추세/정합성 점검(no_data_trend)
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path


def add_months(yyyymm: str, delta: int) -> str:
    year = int(yyyymm[:4])
    month = int(yyyymm[4:])
    ym = year * 12 + (month - 1) + delta
    new_year = ym // 12
    new_month = ym % 12 + 1
    return f"{new_year:04d}{new_month:02d}"


def previous_month(today: date) -> str:
    if today.month == 1:
        return f"{today.year - 1}12"
    return f"{today.year:04d}{today.month - 1:02d}"


def run_command(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="월간 갱신(batch-ingest + aggregate)")
    parser.add_argument("--db-path", default="data/apt.db")
    parser.add_argument("--months-backfill", type=int, default=3, help="재수집할 최근 개월 수 (기본 3)")
    parser.add_argument("--regions", nargs="*", help="특정 지역 코드만 처리")
    parser.add_argument("--raw-xml", choices=["keep", "drop"], default="drop")
    parser.add_argument("--num-of-rows", type=int, default=1000)
    parser.add_argument(
        "--skip-no-data-trend",
        action="store_true",
        help="no_data 추세/정합성 점검 단계를 생략",
    )
    parser.add_argument(
        "--no-data-export",
        help="no_data 점검 결과 저장 경로 (기본: reports/<END_YYYYMM>_no_data_trend.txt)",
    )
    args = parser.parse_args()

    last_month = previous_month(date.today())
    start_yyyymm = add_months(last_month, -(args.months_backfill - 1))
    end_yyyymm = last_month

    project_root = Path(__file__).resolve().parent.parent
    entrypoint = str(project_root / "apt_analysis.py")
    py = sys.executable

    ingest_cmd = [
        py,
        entrypoint,
        "batch-ingest",
        "--db-path",
        args.db_path,
        "--start-yyyymm",
        start_yyyymm,
        "--end-yyyymm",
        end_yyyymm,
        "--raw-xml",
        args.raw_xml,
        "--num-of-rows",
        str(args.num_of_rows),
        "--continue-on-error",
    ]
    if args.regions:
        ingest_cmd += ["--regions", *args.regions]

    aggregate_cmd = [
        py,
        entrypoint,
        "aggregate",
        "--db-path",
        args.db_path,
        "--start-yyyymm",
        start_yyyymm,
        "--end-yyyymm",
        end_yyyymm,
    ]

    stations_rebuild_cmd = [
        py,
        entrypoint,
        "stations",
        "rebuild",
        "--db-path",
        args.db_path,
    ]

    schools_rebuild_cmd = [
        py,
        entrypoint,
        "schools",
        "rebuild",
        "--db-path",
        args.db_path,
    ]

    no_data_script = str(project_root / "scripts" / "no_data_trend.py")
    no_data_export = args.no_data_export or str(project_root / "reports" / f"{end_yyyymm}_no_data_trend.txt")
    no_data_cmd = [
        py,
        no_data_script,
        "--db-path",
        args.db_path,
        "--start-yyyymm",
        start_yyyymm,
        "--end-yyyymm",
        end_yyyymm,
        "--export",
        no_data_export,
    ]

    print(f"[INFO] target_range={start_yyyymm}~{end_yyyymm}")
    run_command(ingest_cmd)
    run_command(aggregate_cmd)
    run_command(stations_rebuild_cmd)
    run_command(schools_rebuild_cmd)
    if args.skip_no_data_trend:
        print("[SKIP] no_data trend check skipped")
    else:
        run_command(no_data_cmd)
    print("[DONE] monthly refresh completed")


if __name__ == "__main__":
    main()
