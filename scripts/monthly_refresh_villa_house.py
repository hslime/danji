#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
연립다세대(villa) / 단독다가구(house) 월간(정기) 갱신 스크립트.

APT용 monthly_refresh.py 와 같은 설계 원칙을 따른다:
  ① 갭 메우기(coverage): 각 지역의 '마지막 수집월'부터 지난달까지 skip 모드로 수집.
     - 이미 success인 달은 API 호출 없이 건너뛴다(며칠·몇 달 걸러 돌려도 중간 갭이 안 생김).
  ② 신선도 갱신(freshness): 최근 N개월(기본 3)을 --overwrite로 재수집.
     - 국토부 신고지연(30일)·거래취소가 이후 몇 주~두 달에 걸쳐 반영되므로 최근 달은 다시 긁어야 확정.
이후 villa/house 각각 aggregate → buildings init 순으로 마스터를 갱신한다.

대상 지역은 기본적으로 '이미 villa/house 수집 이력이 있는 지역'으로 한정한다.
(활성 지역 전체가 아님 — 활성 83개 전부로 빌라를 긁는 실수를 막기 위함.)
--regions 로 명시하면 그 지역만 처리한다.

수집은 멱등(idempotent)하다: 쿼터 초과/중단이 나도 다시 실행하면 이어서 채운다.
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
    return f"{ym // 12:04d}{ym % 12 + 1:02d}"


def previous_month(today: date) -> str:
    if today.month == 1:
        return f"{today.year - 1}12"
    return f"{today.year:04d}{today.month - 1:02d}"


def target_regions(db_path: str, regions: list[str] | None) -> list[str]:
    """처리 대상 지역 코드 목록. 미지정 시 villa/house 수집 이력이 있는 지역."""
    if regions:
        return regions
    conn = sqlite3.connect(db_path)
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT lawd_cd FROM (
                SELECT lawd_cd FROM villa_ingestion_status
                UNION SELECT lawd_cd FROM house_ingestion_status
            ) ORDER BY lawd_cd
            """
        ).fetchall()
    finally:
        conn.close()
    return [r[0] for r in rows]


def earliest_needed_month(db_path: str, table: str, regions: list[str]) -> str | None:
    """대상 지역들의 '마지막 수집월' 중 가장 이른 값. 이력 없으면 None."""
    if not regions:
        return None
    placeholders = ",".join("?" for _ in regions)
    inner = (
        f"SELECT MAX(yyyymm) AS latest FROM {table} "
        f"WHERE lawd_cd IN ({placeholders}) GROUP BY lawd_cd"
    )
    conn = sqlite3.connect(db_path)
    try:
        row = conn.execute(f"SELECT MIN(latest) FROM ({inner})", tuple(regions)).fetchone()
    finally:
        conn.close()
    return row[0] if row and row[0] else None


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    parser = argparse.ArgumentParser(
        description="연립다세대/단독다가구 월간 갱신(커버리지 + 신선도 + 집계 + 건물 마스터)"
    )
    parser.add_argument("--db-path", default="data/apt.db")
    parser.add_argument("--months-backfill", type=int, default=3,
                        help="신선도 재수집(--overwrite) 최근 개월 수 (기본 3)")
    parser.add_argument("--max-months", type=int, default=None,
                        help="갭 메우기 1회 실행당 개월 상한 (기본: 무제한)")
    parser.add_argument("--regions", nargs="*",
                        help="특정 지역 코드만 처리 (기본: villa/house 이력 보유 지역)")
    parser.add_argument("--fallback-start", default="200601",
                        help="수집 이력이 전혀 없는 신규 지역의 시작월 (기본 200601)")
    parser.add_argument("--raw-xml", choices=["keep", "drop"], default="drop")
    parser.add_argument("--num-of-rows", type=int, default=1000)
    parser.add_argument("--buildings-min-transactions", type=int, default=3,
                        help="buildings init 최소 거래 건수 (기본 3)")
    parser.add_argument("--dry-run", action="store_true",
                        help="실제 실행 없이 수행할 명령만 출력")
    args = parser.parse_args()

    regions = target_regions(args.db_path, args.regions)
    if not regions:
        print("[WARN] 처리할 지역이 없습니다. --regions 로 지정하거나 먼저 수집 이력을 만드세요.")
        return

    prev_month = previous_month(date.today())
    freshness_start = add_months(prev_month, -(args.months_backfill - 1))

    project_root = Path(__file__).resolve().parent.parent
    entrypoint = str(project_root / "apt_analysis.py")
    py = sys.executable

    def run(cmd: list[str]) -> None:
        print(f"[RUN] {' '.join(cmd)}")
        if not args.dry_run:
            subprocess.run(cmd, check=True)

    def batch_ingest_cmd(ptype: str, start_ym: str, end_ym: str, overwrite: bool) -> list[str]:
        cmd = [
            py, entrypoint, f"{ptype}-batch-ingest",
            "--db-path", args.db_path,
            "--start-yyyymm", start_ym,
            "--end-yyyymm", end_ym,
            "--raw-xml", args.raw_xml,
            "--num-of-rows", str(args.num_of_rows),
            "--continue-on-error",
            "--regions", *regions,
        ]
        if overwrite:
            cmd.append("--overwrite")
        return cmd

    # villa/house 각각 처리
    for ptype, label in (("villa", "연립다세대"), ("house", "단독다가구")):
        table = f"{ptype}_ingestion_status"
        earliest = earliest_needed_month(args.db_path, table, regions)
        coverage_start = earliest if earliest else args.fallback_start
        if earliest is None:
            print(f"[WARN] {label}: {regions} 수집 이력 없음 → "
                  f"{args.fallback_start}부터 전체 수집합니다.")

        agg_start = min(coverage_start, freshness_start)
        agg_end = prev_month
        print(f"[INFO] {label} regions={regions} coverage_start={coverage_start} "
              f"freshness={freshness_start}~{prev_month} agg={agg_start}~{agg_end}")

        # ① 갭 메우기 (skip 모드): 신선도 창 이전까지만
        if coverage_start < freshness_start:
            coverage_end = add_months(freshness_start, -1)
            if args.max_months and args.max_months > 0:
                capped = add_months(coverage_start, args.max_months - 1)
                if capped < coverage_end:
                    coverage_end = capped
            run(batch_ingest_cmd(ptype, coverage_start, coverage_end, overwrite=False))

        # ② 신선도 갱신 (overwrite)
        run(batch_ingest_cmd(ptype, freshness_start, prev_month, overwrite=True))

        # ③ 월별 집계
        run([py, entrypoint, f"{ptype}-aggregate",
             "--db-path", args.db_path,
             "--start-yyyymm", agg_start, "--end-yyyymm", agg_end])

        # ④ 건물 마스터 갱신
        run([py, entrypoint, f"{ptype}-buildings", "init",
             "--db-path", args.db_path,
             "--min-transactions", str(args.buildings_min_transactions)])

    print("[DONE] villa/house monthly refresh completed")


if __name__ == "__main__":
    main()
