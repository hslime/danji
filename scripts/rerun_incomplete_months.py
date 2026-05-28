#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
수집 불완전 월 재수집 스크립트.

대상:
- status = 'failed'
- status = 'partial' 중 raw shortfall 케이스
- (하위 호환) raw_items_count 미기록 partial
"""
from __future__ import annotations

import argparse
import sqlite3
import subprocess
import sys
from pathlib import Path


def load_targets(db_path: str, lawd_cd: str | None, limit: int | None) -> list[tuple[str, str]]:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("PRAGMA table_info(ingestion_month_status)")
    columns = {row[1] for row in cur.fetchall()}

    has_raw_items_count = "raw_items_count" in columns

    if has_raw_items_count:
        query = """
        SELECT lawd_cd, yyyymm
        FROM ingestion_month_status
        WHERE
            status = 'failed'
            OR (
                status = 'partial'
                AND (
                    expected_total IS NULL
                    OR raw_items_count IS NULL
                    OR raw_items_count < expected_total
                )
            )
        """
    else:
        query = """
        SELECT lawd_cd, yyyymm
        FROM ingestion_month_status
        WHERE
            status = 'failed'
            OR (
                status = 'partial'
                AND expected_total IS NOT NULL
                AND fetched_rows IS NOT NULL
                AND fetched_rows < expected_total
            )
        """
    params: list[object] = []
    if lawd_cd:
        query += " AND lawd_cd = ?"
        params.append(lawd_cd)
    query += " ORDER BY yyyymm, lawd_cd"
    if limit:
        query += " LIMIT ?"
        params.append(limit)

    cur.execute(query, params)
    rows = [(row[0], row[1]) for row in cur.fetchall()]
    conn.close()
    return rows


def run_command(cmd: list[str]) -> None:
    print(f"[RUN] {' '.join(cmd)}")
    subprocess.run(cmd, check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="불완전 월(부분/실패) 재수집")
    parser.add_argument("--db-path", default="data/apt.db")
    parser.add_argument("--lawd-cd", help="특정 지역 코드만 재수집")
    parser.add_argument("--limit", type=int, default=20, help="최대 처리 건수")
    parser.add_argument("--raw-xml", choices=["keep", "drop"], default="drop")
    parser.add_argument("--num-of-rows", type=int, default=1000)
    args = parser.parse_args()

    targets = load_targets(args.db_path, args.lawd_cd, args.limit)
    if not targets:
        print("[INFO] rerun target not found")
        return

    project_root = Path(__file__).resolve().parent.parent
    entrypoint = str(project_root / "apt_analysis.py")
    py = sys.executable

    for lawd_cd, yyyymm in targets:
        ingest_cmd = [
            py,
            entrypoint,
            "ingest",
            "--db-path",
            args.db_path,
            "--lawd-cd",
            lawd_cd,
            "--start-yyyymm",
            yyyymm,
            "--end-yyyymm",
            yyyymm,
            "--raw-xml",
            args.raw_xml,
            "--num-of-rows",
            str(args.num_of_rows),
        ]
        aggregate_cmd = [
            py,
            entrypoint,
            "aggregate",
            "--db-path",
            args.db_path,
            "--start-yyyymm",
            yyyymm,
            "--end-yyyymm",
            yyyymm,
        ]
        stations_rebuild_cmd = [
            py,
            entrypoint,
            "stations",
            "rebuild",
            "--db-path",
            args.db_path,
            "--region-code",
            lawd_cd,
        ]
        schools_rebuild_cmd = [
            py,
            entrypoint,
            "schools",
            "rebuild",
            "--db-path",
            args.db_path,
            "--region-code",
            lawd_cd,
        ]
        run_command(ingest_cmd)
        run_command(aggregate_cmd)
        run_command(stations_rebuild_cmd)
        run_command(schools_rebuild_cmd)

    print(f"[DONE] rerun completed ({len(targets)} months)")


if __name__ == "__main__":
    main()
