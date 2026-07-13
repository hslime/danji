#!/usr/bin/env python3
"""
gen_redev_data.py — Query apt.db for villa/house quarterly price data.

Usage:
    python scripts/redev/gen_redev_data.py \
        --sgg_cd 11650 \
        --umd_nm 방배동 \
        --db data/apt.db \
        --out docs/templates/_chart_data.js

Output: a JS file with QUARTERS, VILLA_* and HOUSE_* arrays for Chart.js.
"""

import argparse
import sqlite3
import json
from pathlib import Path
from collections import defaultdict

VILLA_TABLE = "villa_transactions"
HOUSE_TABLE = "house_transactions"

SIZE_BINS = [
    ("원룸",   0,  33),
    ("투룸",  33,  60),
    ("쓰리룸", 60,  85),
    ("대형",  85, 9999),
]
MIN_TXNS = 2


def quarter(ym: str) -> str:
    y, m = int(ym[:4]), int(ym[4:6])
    q = (m - 1) // 3 + 1
    return f"{y}Q{q}"


def range_quarters(start_ym: str, end_ym: str) -> list[str]:
    sy, sm = int(start_ym[:4]), int(start_ym[4:6])
    ey, em = int(end_ym[:4]), int(end_ym[4:6])
    qs = []
    y, m = sy, ((sm - 1) // 3) * 3 + 1
    while (y, m) <= (ey, em):
        q = (m - 1) // 3 + 1
        qs.append(f"{y}Q{q}")
        m += 3
        if m > 12:
            m = 1
            y += 1
    return qs


def _bonbun_clause_villa(bonbun_min: int | None, bonbun_max: int | None) -> str:
    """Return extra WHERE clause filtering villa jibun by bonbun range.

    jibun field looks like '946-8' or '946'. We extract the integer before '-'
    and compare it against [bonbun_min, bonbun_max].
    """
    if bonbun_min is None and bonbun_max is None:
        return ""
    # Extract bonbun: part before '-', or whole string if no '-'
    expr = "CAST(SUBSTR(jibun, 1, CASE WHEN INSTR(jibun,'-')>0 THEN INSTR(jibun,'-')-1 ELSE LENGTH(jibun) END) AS INTEGER)"
    parts = []
    if bonbun_min is not None:
        parts.append(f"{expr} >= {bonbun_min}")
    if bonbun_max is not None:
        parts.append(f"{expr} <= {bonbun_max}")
    return " AND " + " AND ".join(parts)


def _bonbun_clause_house(bonbun_min: int | None, bonbun_max: int | None) -> str:
    """Return extra WHERE clause for house jibun (masked as '9**', '8**', etc.).

    House jibun data is privacy-masked: the last digits are replaced with '*'.
    We can only match on the leading digit characters that are not masked.
    Strategy: collect all unique hundreds-digit prefixes in [bonbun_min, bonbun_max]
    and build OR-LIKE clauses (e.g. jibun LIKE '9%').
    """
    if bonbun_min is None and bonbun_max is None:
        return ""
    lo = bonbun_min or 0
    hi = bonbun_max or 9999
    # Determine the set of first characters (hundreds or thousands) in range
    prefixes = set()
    for n in range(lo, hi + 1, max(1, (hi - lo) // 200)):
        prefixes.add(str(n)[0])  # first digit only — matches masked format
    # also add edge values
    prefixes.add(str(lo)[0])
    prefixes.add(str(hi)[0])
    likes = " OR ".join(f"jibun LIKE '{p}%'" for p in sorted(prefixes))
    return f" AND ({likes})"


def fetch_villa(conn: sqlite3.Connection, sgg_cd: str, umd_nm: str,
                bonbun_min: int | None = None, bonbun_max: int | None = None):
    extra = _bonbun_clause_villa(bonbun_min, bonbun_max)
    cur = conn.execute(
        f"""
        SELECT deal_ym, exclu_use_ar, deal_amount
        FROM {VILLA_TABLE}
        WHERE sgg_cd = ? AND umd_nm = ?
          AND exclu_use_ar IS NOT NULL AND deal_amount IS NOT NULL AND deal_amount > 0
          AND is_canceled = 0
          {extra}
        ORDER BY deal_ym
        """,
        (sgg_cd, umd_nm),
    )
    return cur.fetchall()


def fetch_house(conn: sqlite3.Connection, sgg_cd: str, umd_nm: str,
                bonbun_min: int | None = None, bonbun_max: int | None = None):
    extra = _bonbun_clause_house(bonbun_min, bonbun_max)
    cur = conn.execute(
        f"""
        SELECT deal_ym, exclu_use_ar, deal_amount
        FROM {HOUSE_TABLE}
        WHERE sgg_cd = ? AND umd_nm = ?
          AND exclu_use_ar IS NOT NULL AND deal_amount IS NOT NULL AND deal_amount > 0
          AND is_canceled = 0
          {extra}
        ORDER BY deal_ym
        """,
        (sgg_cd, umd_nm),
    )
    return cur.fetchall()


def aggregate_villa(rows, all_quarters):
    buckets = {name: defaultdict(list) for name, *_ in SIZE_BINS}
    vol = defaultdict(int)

    for ym, area, price in rows:
        q = quarter(ym)
        if q not in set(all_quarters):
            continue
        vol[q] += 1
        for name, lo, hi in SIZE_BINS:
            if lo <= area < hi:
                buckets[name][q].append(price)
                break

    def avg_or_null(lst):
        return round(sum(lst) / len(lst), 1) if len(lst) >= MIN_TXNS else None

    result = {}
    for name, *_ in SIZE_BINS:
        result[name] = [avg_or_null(buckets[name].get(q, [])) for q in all_quarters]
    result["VOL"] = [vol.get(q, 0) for q in all_quarters]
    return result


def aggregate_house(rows):
    by_year = defaultdict(list)
    vol_by_year = defaultdict(int)
    for ym, area, price in rows:
        y = ym[:4]
        by_year[y].append(price)
        vol_by_year[y] += 1

    years = sorted(by_year.keys())
    avgs = [round(sum(by_year[y]) / len(by_year[y]), 1) if by_year[y] else None for y in years]
    vols = [vol_by_year[y] for y in years]
    return years, avgs, vols


def js_array(values, name, indent=0):
    pad = " " * indent
    items = ", ".join("null" if v is None else str(v) for v in values)
    return f"{pad}const {name} = [{items}];"


def js_str_array(values, name, indent=0):
    pad = " " * indent
    items = ", ".join(f'"{v}"' for v in values)
    return f"{pad}const {name} = [{items}];"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sgg_cd",  required=True, help="법정동 시군구 코드 (e.g. 11650)")
    ap.add_argument("--umd_nm",  required=True, help="읍면동명 (e.g. 방배동)")
    ap.add_argument("--db",      default="data/apt.db", help="SQLite DB 경로")
    ap.add_argument("--out",     required=True, help="출력 JS 파일 경로")
    ap.add_argument("--start_ym", default="200601", help="시작 년월 YYYYMM")
    ap.add_argument("--end_ym",   default=None, help="종료 년월 YYYYMM (default: latest in DB)")
    ap.add_argument("--bonbun_min", type=int, default=None, help="지번 본번 최솟값 (구역 필터)")
    ap.add_argument("--bonbun_max", type=int, default=None, help="지번 본번 최댓값 (구역 필터)")
    args = ap.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        raise FileNotFoundError(f"DB not found: {db_path}")

    conn = sqlite3.connect(db_path)

    if args.end_ym is None:
        cur = conn.execute(
            f"SELECT MAX(deal_ym) FROM {VILLA_TABLE} WHERE sgg_cd = ? AND umd_nm = ?",
            (args.sgg_cd, args.umd_nm),
        )
        row = cur.fetchone()
        args.end_ym = row[0] if row and row[0] else "202604"

    all_quarters = range_quarters(args.start_ym, args.end_ym)

    villa_rows = fetch_villa(conn, args.sgg_cd, args.umd_nm, args.bonbun_min, args.bonbun_max)
    house_rows = fetch_house(conn, args.sgg_cd, args.umd_nm, args.bonbun_min, args.bonbun_max)
    conn.close()

    villa = aggregate_villa(villa_rows, all_quarters)
    house_years, house_avgs, house_vols = aggregate_house(house_rows)

    lines = [
        "// Auto-generated by gen_redev_data.py — do not edit manually",
        f"// sgg_cd={args.sgg_cd}  umd_nm={args.umd_nm}  {args.start_ym}~{args.end_ym}",
        "",
        js_str_array(all_quarters, "QUARTERS"),
        js_array(villa["원룸"],   "VILLA_원룸"),
        js_array(villa["투룸"],   "VILLA_투룸"),
        js_array(villa["쓰리룸"], "VILLA_쓰리룸"),
        js_array(villa["대형"],   "VILLA_대형"),
        js_array(villa["VOL"],    "VILLA_VOL"),
        "",
        js_str_array(house_years, "HOUSE_YEARS"),
        js_array(house_avgs, "HOUSE_AVG"),
        js_array(house_vols, "HOUSE_VOL"),
    ]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"[gen_redev_data] Written: {out_path}  ({len(all_quarters)} quarters, {len(villa_rows)} villa rows)")


if __name__ == "__main__":
    main()
