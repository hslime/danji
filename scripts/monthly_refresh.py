#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
월간(정기) 갱신 스크립트.

설계 원칙 — "커버리지"와 "신선도"를 분리한다:
  ① 갭 메우기(coverage): DB에 기록된 '마지막 수집월'부터 지난달까지 skip 모드로 수집.
     - 고정 창이 아니라 실제 마지막 수집월 기준이라, 몇 달 걸러 돌려도 중간 갭이 안 생김.
     - 이미 success인 달은 API 호출 없이 건너뛰므로, 갭이 넓어도 비용은 실제 빈 달 수만큼.
  ② 신선도 갱신(freshness): 최근 N개월(기본 3)을 --overwrite로 재수집.
     - 국토부는 신고지연(30일)·거래취소를 이후 몇 주~두 달에 걸쳐 반영 → 최근 몇 달은 다시 긁어야 확정.

이후 같은 범위를 aggregate → complexes init(신규 단지 마스터 반영)
→ stations/schools rebuild → no_data 추세 점검 순으로 처리한다.

수집은 멱등(idempotent)하다: 쿼터 초과/중단이 나도 다시 실행하면 이어서 채운다.
대량 백필 시 --max-months 로 1회 실행당 커버리지 개월 상한을 둘 수 있다(오래된 달부터 채움).
"""
from __future__ import annotations

import argparse
import sqlite3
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


def earliest_needed_month(db_path: str, regions: list[str] | None = None) -> str | None:
    """대상 지역들의 '마지막 수집월' 중 가장 이른 값을 반환한다.

    이 값부터 커버리지 수집을 시작하면, 가장 뒤처진 지역까지 갭 없이 채워진다.
    대상 지역에 수집 이력이 전혀 없으면 None.
    """
    if regions:
        placeholders = ",".join("?" for _ in regions)
        inner = (
            "SELECT MAX(yyyymm) AS latest FROM ingestion_month_status "
            f"WHERE lawd_cd IN ({placeholders}) GROUP BY lawd_cd"
        )
        params: tuple[str, ...] = tuple(regions)
    else:
        inner = (
            "SELECT MAX(s.yyyymm) AS latest FROM ingestion_month_status s "
            "JOIN regions r ON r.lawd_cd = s.lawd_cd "
            "WHERE r.is_active = 1 GROUP BY s.lawd_cd"
        )
        params = ()

    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(f"SELECT MIN(latest) FROM ({inner})", params).fetchone()
    finally:
        conn.close()
    return row[0] if row and row[0] else None


def run_command(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main() -> None:
    # 한글 help/에러 메시지가 cp949 콘솔에서 UnicodeEncodeError를 내지 않도록 UTF-8로 재설정.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(description="월간 갱신(커버리지 + 신선도 재수집 + 집계 + 마스터 갱신)")
    parser.add_argument("--db-path", default="data/apt.db")
    parser.add_argument(
        "--months-backfill",
        type=int,
        default=3,
        help="신선도 재수집(--overwrite) 최근 개월 수 (기본 3)",
    )
    parser.add_argument(
        "--max-months",
        type=int,
        default=None,
        help="갭 메우기(coverage) 1회 실행당 개월 상한 (기본: 무제한, 오래된 달부터 채움)",
    )
    parser.add_argument("--regions", nargs="*", help="특정 지역 코드만 처리")
    parser.add_argument("--raw-xml", choices=["keep", "drop"], default="drop")
    parser.add_argument("--num-of-rows", type=int, default=1000)
    parser.add_argument(
        "--complexes-min-transactions",
        type=int,
        default=5,
        help="complexes init 최소 거래 건수 (기본 5)",
    )
    parser.add_argument(
        "--skip-complexes-init",
        action="store_true",
        help="신규 단지 마스터 갱신(complexes init) 단계를 생략",
    )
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

    prev_month = previous_month(date.today())
    # 신선도 재수집 창: [freshness_start, prev_month]
    freshness_start = add_months(prev_month, -(args.months_backfill - 1))
    # 커버리지 시작: 대상 지역들의 마지막 수집월 (없으면 신선도 창부터)
    earliest = earliest_needed_month(args.db_path, args.regions)
    coverage_start = earliest if earliest else freshness_start
    if earliest is None:
        target = "지정한 지역" if args.regions else "활성 지역"
        print(f"[WARN] {target}의 수집 이력을 찾지 못했습니다. "
              f"전체 백필 없이 최근 {args.months_backfill}개월"
              f"({freshness_start}~{prev_month})만 수집합니다.")

    project_root = Path(__file__).resolve().parent.parent
    entrypoint = str(project_root / "apt_analysis.py")
    py = sys.executable

    def batch_ingest_cmd(start_ym: str, end_ym: str, overwrite: bool) -> list[str]:
        cmd = [
            py, entrypoint, "batch-ingest",
            "--db-path", args.db_path,
            "--start-yyyymm", start_ym,
            "--end-yyyymm", end_ym,
            "--raw-xml", args.raw_xml,
            "--num-of-rows", str(args.num_of_rows),
            "--continue-on-error",
        ]
        if overwrite:
            cmd.append("--overwrite")
        if args.regions:
            cmd += ["--regions", *args.regions]
        return cmd

    commands: list[list[str]] = []

    # ① 갭 메우기: 신선도 창보다 더 과거에 채울 달이 있을 때만 (skip 모드).
    #    freshness 창과 겹치는 최근 달은 ②에서 overwrite로 처리하므로 여기선 그 이전까지만.
    if coverage_start < freshness_start:
        coverage_end = add_months(freshness_start, -1)
        if args.max_months and args.max_months > 0:
            capped_end = add_months(coverage_start, args.max_months - 1)
            if capped_end < coverage_end:
                coverage_end = capped_end
        commands.append(batch_ingest_cmd(coverage_start, coverage_end, overwrite=False))

    # ② 신선도 갱신: 최근 N개월 overwrite (지연신고·취소 반영).
    commands.append(batch_ingest_cmd(freshness_start, prev_month, overwrite=True))

    # 집계/점검 범위: 실제로 손댄 가장 이른 달부터 지난달까지.
    agg_start = min(coverage_start, freshness_start)
    agg_end = prev_month

    commands.append([
        py, entrypoint, "aggregate",
        "--db-path", args.db_path,
        "--start-yyyymm", agg_start,
        "--end-yyyymm", agg_end,
    ])

    if not args.skip_complexes_init:
        commands.append([
            py, entrypoint, "complexes", "init",
            "--db-path", args.db_path,
            "--min-transactions", str(args.complexes_min_transactions),
        ])

    commands.append([
        py, entrypoint, "stations", "rebuild",
        "--db-path", args.db_path,
    ])
    commands.append([
        py, entrypoint, "schools", "rebuild",
        "--db-path", args.db_path,
    ])

    no_data_export = args.no_data_export or str(
        project_root / "reports" / f"{agg_end}_no_data_trend.txt"
    )
    no_data_cmd = [
        py, str(project_root / "scripts" / "no_data_trend.py"),
        "--db-path", args.db_path,
        "--start-yyyymm", agg_start,
        "--end-yyyymm", agg_end,
        "--export", no_data_export,
    ]

    print(f"[INFO] prev_month={prev_month} coverage_start={coverage_start} "
          f"freshness={freshness_start}~{prev_month} agg={agg_start}~{agg_end}")
    for cmd in commands:
        run_command(cmd)
    if args.skip_no_data_trend:
        print("[SKIP] no_data trend check skipped")
    else:
        run_command(no_data_cmd)
    print("[DONE] monthly refresh completed")


if __name__ == "__main__":
    main()
