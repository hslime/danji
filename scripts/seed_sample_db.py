"""
기존 apt.db에서 각 테이블당 1행을 추출해 apt_sample.db를 생성합니다.
사용법: python scripts/seed_sample_db.py --source data/apt.db --output data/apt_sample.db
"""
import sqlite3
import argparse
import pathlib

TABLES = [
    "transactions",
    "regions",
    "ingestion_month_status",
    "complexes",
    "complex_monthly_stats",
    "complex_nearest_station",
    "complex_nearest_school",
    "stations",
    "schools",
    "villa_transactions",
    "villa_buildings",
    "villa_monthly_stats",
    "villa_ingestion_status",
    "house_transactions",
    "house_buildings",
    "house_monthly_stats",
    "house_ingestion_status",
]


def seed(source: str, output: str) -> None:
    pathlib.Path(output).unlink(missing_ok=True)
    src = sqlite3.connect(source)
    dst = sqlite3.connect(output)
    src.row_factory = sqlite3.Row

    schema_rows = src.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"
    ).fetchall()
    for row in schema_rows:
        try:
            dst.execute(row[0])
        except Exception:
            pass

    for table in TABLES:
        try:
            row = src.execute(f"SELECT * FROM {table} LIMIT 1").fetchone()
            if row:
                cols = list(row.keys())
                placeholders = ", ".join(["?"] * len(cols))
                dst.execute(
                    f"INSERT OR IGNORE INTO {table} ({', '.join(cols)}) VALUES ({placeholders})",
                    list(row),
                )
                print(f"  {table}: 1행 삽입")
            else:
                print(f"  {table}: 데이터 없음 (스키마만)")
        except Exception as e:
            print(f"  {table}: 오류 - {e}")

    dst.commit()
    src.close()
    dst.close()
    size = pathlib.Path(output).stat().st_size // 1024
    print(f"\n완료: {output} ({size} KB)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default="data/apt.db")
    parser.add_argument("--output", default="data/apt_sample.db")
    args = parser.parse_args()
    seed(args.source, args.output)
