#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate a school-distance bonus distribution report."""

from __future__ import annotations

import argparse
import importlib
import math
import sqlite3
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _percentile(sorted_values: list[float], p: int) -> float:
    if not sorted_values:
        return 0.0
    index = max(0, min(len(sorted_values) - 1, math.floor((p / 100) * (len(sorted_values) - 1))))
    return float(sorted_values[index])


def build_report(db_path: str, top_n: int) -> str:
    data_service_mod = importlib.import_module("src.web.data_service")
    school_bonus_fn = data_service_mod._school_distance_bonus

    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()

        schools_count = int(cur.execute("SELECT COUNT(*) AS cnt FROM schools").fetchone()["cnt"])
        mapped_count = int(cur.execute("SELECT COUNT(*) AS cnt FROM complex_nearest_school").fetchone()["cnt"])

        distance_rows = cur.execute(
            "SELECT distance_m FROM complex_nearest_school WHERE distance_m IS NOT NULL ORDER BY distance_m"
        ).fetchall()
        distances = [float(row["distance_m"]) for row in distance_rows]
        bonuses = [float(school_bonus_fn(distance)) for distance in distances]

        thresholds = [120, 200, 300, 500, 1000, 1500, 2000, 3000, 5000]
        threshold_lines: list[str] = []
        for threshold in thresholds:
            matched = sum(1 for distance in distances if distance <= threshold)
            ratio = 0.0 if not distances else (matched / len(distances)) * 100.0
            threshold_lines.append(f"- <= {threshold:4d}m: {matched:4d} ({ratio:5.1f}%)")

        bonus_tiers = sorted(set(bonuses), reverse=True)
        bonus_lines: list[str] = []
        for tier in bonus_tiers:
            count = sum(1 for bonus in bonuses if bonus == tier)
            ratio = 0.0 if not bonuses else (count / len(bonuses)) * 100.0
            bonus_lines.append(f"- {tier:>4.1f}: {count:4d} ({ratio:5.1f}%)")

        region_rows = cur.execute(
            """
            SELECT
                c.lawd_cd,
                COUNT(*) AS complexes,
                ROUND(AVG(cns.distance_m), 1) AS avg_distance_m,
                SUM(CASE WHEN cns.distance_m <= 500 THEN 1 ELSE 0 END) AS within_500m
            FROM complex_nearest_school cns
            JOIN complexes c ON c.apt_seq = cns.apt_seq
            GROUP BY c.lawd_cd
            HAVING COUNT(*) > 0
            ORDER BY avg_distance_m ASC
            LIMIT ?
            """,
            (top_n,),
        ).fetchall()

        region_lines: list[str] = []
        for row in region_rows:
            complexes = int(row["complexes"])
            within_500m = int(row["within_500m"])
            ratio = (within_500m / complexes) * 100.0
            region_lines.append(
                f"- {row['lawd_cd']}: avg={row['avg_distance_m']}m, "
                f"<=500m={within_500m}/{complexes} ({ratio:.1f}%)"
            )

        lines = [
            "# School Bonus Distribution Report",
            "",
            f"- db_path: {db_path}",
            f"- schools: {schools_count}",
            f"- mapped_complexes: {mapped_count}",
            "",
            "## Distance Percentiles",
            f"- p05: {_percentile(distances, 5):.1f}m",
            f"- p10: {_percentile(distances, 10):.1f}m",
            f"- p25: {_percentile(distances, 25):.1f}m",
            f"- p50: {_percentile(distances, 50):.1f}m",
            f"- p75: {_percentile(distances, 75):.1f}m",
            f"- p90: {_percentile(distances, 90):.1f}m",
            f"- p95: {_percentile(distances, 95):.1f}m",
            "",
            "## Distance Threshold Coverage",
            *threshold_lines,
            "",
            "## Bonus Tier Distribution",
            *bonus_lines,
            "",
            f"## Best Regions by Average Distance (top {top_n})",
            *region_lines,
        ]
        return "\n".join(lines)
    finally:
        conn.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate school bonus distribution report")
    parser.add_argument("--db-path", default="data/apt.db")
    parser.add_argument("--top-n", type=int, default=10)
    parser.add_argument("--output", help="Optional report file path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = build_report(db_path=args.db_path, top_n=args.top_n)
    print(report)

    if args.output:
        output_path = Path(args.output)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(report, encoding="utf-8")
        print(f"\n[WRITE] {output_path}")


if __name__ == "__main__":
    main()
