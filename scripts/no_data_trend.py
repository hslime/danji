#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
status_reason='no_data' 추세 점검 스크립트.

기능:
- 월별 no_data 건수 집계
- no_data인데 거래 원장(transactions)이 존재하는 불일치 탐지
- 범위 내 모든 월에서 반복되는(sticky) no_data 지역 코드 식별
"""
from __future__ import annotations

import argparse
import json
import sqlite3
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


def month_range(start_yyyymm: str, end_yyyymm: str) -> list[str]:
    start_y = int(start_yyyymm[:4])
    start_m = int(start_yyyymm[4:])
    end_y = int(end_yyyymm[:4])
    end_m = int(end_yyyymm[4:])

    start_ord = start_y * 12 + start_m
    end_ord = end_y * 12 + end_m
    if start_ord > end_ord:
        raise ValueError(f"invalid range: {start_yyyymm} > {end_yyyymm}")

    months: list[str] = []
    y, m = start_y, start_m
    while True:
        months.append(f"{y:04d}{m:02d}")
        if y == end_y and m == end_m:
            break
        m += 1
        if m == 13:
            y += 1
            m = 1
    return months


def resolve_range(
    start_yyyymm: str | None,
    end_yyyymm: str | None,
    months: int,
    today: date | None = None,
) -> tuple[str, str]:
    if (start_yyyymm is None) != (end_yyyymm is None):
        raise ValueError("--start-yyyymm and --end-yyyymm must be provided together")

    if start_yyyymm and end_yyyymm:
        month_range(start_yyyymm, end_yyyymm)
        return start_yyyymm, end_yyyymm

    if months <= 0:
        raise ValueError("--months must be a positive integer")

    reference_day = today or date.today()
    resolved_end = previous_month(reference_day)
    resolved_start = add_months(resolved_end, -(months - 1))
    return resolved_start, resolved_end


def _has_raw_items_count(cur: sqlite3.Cursor) -> bool:
    cur.execute("PRAGMA table_info(ingestion_month_status)")
    columns = {row[1] for row in cur.fetchall()}
    return "raw_items_count" in columns


def build_no_data_summary(db_path: str, start_yyyymm: str, end_yyyymm: str) -> dict:
    months = month_range(start_yyyymm, end_yyyymm)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute(
        """
        SELECT yyyymm, COUNT(*)
        FROM ingestion_month_status
        WHERE status_reason = 'no_data'
          AND yyyymm BETWEEN ? AND ?
        GROUP BY yyyymm
        """,
        (start_yyyymm, end_yyyymm),
    )
    monthly_counts_map = {row[0]: row[1] for row in cur.fetchall()}
    monthly_counts = [(yyyymm, monthly_counts_map.get(yyyymm, 0)) for yyyymm in months]

    cur.execute(
        """
        SELECT COUNT(*)
        FROM ingestion_month_status
        WHERE status_reason = 'no_data'
          AND yyyymm BETWEEN ? AND ?
        """,
        (start_yyyymm, end_yyyymm),
    )
    total_no_data = cur.fetchone()[0]

    cur.execute(
        """
        SELECT
            ims.lawd_cd,
            COALESCE(r.region_name, '(unknown)') AS region_name,
            COUNT(*) AS months_with_no_data
        FROM ingestion_month_status ims
        LEFT JOIN regions r ON r.lawd_cd = ims.lawd_cd
        WHERE ims.status_reason = 'no_data'
          AND ims.yyyymm BETWEEN ? AND ?
        GROUP BY ims.lawd_cd, r.region_name
        ORDER BY ims.lawd_cd
        """,
        (start_yyyymm, end_yyyymm),
    )
    no_data_regions = [
        {
            "lawd_cd": row[0],
            "region_name": row[1],
            "months_with_no_data": row[2],
        }
        for row in cur.fetchall()
    ]
    sticky_regions = [
        row
        for row in no_data_regions
        if row["months_with_no_data"] == len(months)
    ]

    cur.execute(
        """
        SELECT COUNT(*)
        FROM ingestion_month_status ims
        WHERE ims.status_reason = 'no_data'
          AND ims.yyyymm BETWEEN ? AND ?
          AND EXISTS (
              SELECT 1
              FROM transactions t
              WHERE t.lawd_cd = ims.lawd_cd
                AND t.deal_ym = ims.yyyymm
          )
        """,
        (start_yyyymm, end_yyyymm),
    )
    inconsistency_count = cur.fetchone()[0]

    if _has_raw_items_count(cur):
        cur.execute(
            """
            SELECT COUNT(*)
            FROM ingestion_month_status
            WHERE status_reason = 'no_data'
              AND yyyymm BETWEEN ? AND ?
              AND COALESCE(expected_total, 0) = 0
              AND COALESCE(raw_items_count, 0) = 0
              AND COALESCE(fetched_rows, 0) = 0
            """,
            (start_yyyymm, end_yyyymm),
        )
    else:
        cur.execute(
            """
            SELECT COUNT(*)
            FROM ingestion_month_status
            WHERE status_reason = 'no_data'
              AND yyyymm BETWEEN ? AND ?
              AND COALESCE(expected_total, 0) = 0
              AND COALESCE(fetched_rows, 0) = 0
            """,
            (start_yyyymm, end_yyyymm),
        )
    all_zero_count = cur.fetchone()[0]

    conn.close()

    return {
        "start_yyyymm": start_yyyymm,
        "end_yyyymm": end_yyyymm,
        "months": months,
        "monthly_counts": monthly_counts,
        "total_no_data": total_no_data,
        "unique_no_data_regions": len(no_data_regions),
        "no_data_regions": no_data_regions,
        "sticky_regions": sticky_regions,
        "inconsistency_count": inconsistency_count,
        "all_zero_count": all_zero_count,
    }


def format_summary_text(summary: dict) -> str:
    lines = [
        f"[INFO] target_range={summary['start_yyyymm']}~{summary['end_yyyymm']} months={len(summary['months'])}",
        f"[INFO] total_no_data={summary['total_no_data']} unique_regions={summary['unique_no_data_regions']}",
        "[INFO] monthly_no_data_counts",
    ]

    for yyyymm, count in summary["monthly_counts"]:
        lines.append(f"- {yyyymm}: {count}")

    sticky_codes = [row["lawd_cd"] for row in summary["sticky_regions"]]
    lines.append(f"[INFO] sticky_regions_all_months={len(sticky_codes)}")
    if sticky_codes:
        lines.append(f"- codes: {', '.join(sticky_codes)}")

    lines.append(
        f"[INFO] all_zero_counters={summary['all_zero_count']}/{summary['total_no_data']}"
    )
    lines.append(
        f"[INFO] no_data_with_transactions={summary['inconsistency_count']}"
    )

    if summary["inconsistency_count"] == 0:
        lines.append("[OK] no inconsistent no_data rows found")
    else:
        lines.append("[WARN] inconsistent no_data rows found")

    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="status_reason=no_data 추세/정합성 점검")
    parser.add_argument("--db-path", default="data/apt.db")
    parser.add_argument("--start-yyyymm")
    parser.add_argument("--end-yyyymm")
    parser.add_argument("--months", type=int, default=3, help="범위 미지정 시 최근 개월 수")
    parser.add_argument("--export", help="요약 텍스트 저장 경로")
    parser.add_argument("--json", action="store_true", dest="as_json", help="JSON 출력")
    parser.add_argument(
        "--fail-on-inconsistency",
        action="store_true",
        help="불일치(no_data + transactions 존재) 발견 시 exit code 2",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    start_yyyymm, end_yyyymm = resolve_range(
        args.start_yyyymm,
        args.end_yyyymm,
        args.months,
    )
    summary = build_no_data_summary(args.db_path, start_yyyymm, end_yyyymm)

    if args.as_json:
        output = json.dumps(summary, ensure_ascii=False, indent=2)
    else:
        output = format_summary_text(summary)

    print(output)

    if args.export:
        export_path = Path(args.export)
        export_path.parent.mkdir(parents=True, exist_ok=True)
        export_path.write_text(output + "\n", encoding="utf-8")

    if args.fail_on_inconsistency and summary["inconsistency_count"] > 0:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
