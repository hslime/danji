#!/usr/bin/env python3
"""Read-only DB lookup helper for the /apt skill.

Usage:
    python scripts/lookup_db.py --db data/apt.db --umd 방배동
    python scripts/lookup_db.py --db data/apt.db --umd 방배동 --sgg 11650
"""
import argparse, sqlite3, sys
sys.stdout.reconfigure(encoding="utf-8")

ap = argparse.ArgumentParser()
ap.add_argument("--db",  default="data/apt.db")
ap.add_argument("--umd", required=True, help="읍면동명 (LIKE 검색)")
ap.add_argument("--sgg", default=None,  help="sgg_cd 필터 (선택)")
ap.add_argument("--limit", type=int, default=10)
args = ap.parse_args()

conn = sqlite3.connect(args.db)
if args.sgg:
    rows = conn.execute(
        "SELECT DISTINCT sgg_cd, umd_nm FROM villa_transactions "
        "WHERE umd_nm LIKE ? AND sgg_cd = ? LIMIT ?",
        (f"%{args.umd}%", args.sgg, args.limit)
    ).fetchall()
else:
    rows = conn.execute(
        "SELECT DISTINCT sgg_cd, umd_nm FROM villa_transactions "
        "WHERE umd_nm LIKE ? LIMIT ?",
        (f"%{args.umd}%", args.limit)
    ).fetchall()

for r in rows:
    print(r)
