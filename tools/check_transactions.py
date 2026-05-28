import sqlite3
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
db_path = str(repo_root / "data" / "apt.db")
lawd_cd = "11650"  # 서초구
yyyymm = "202512"

conn = sqlite3.connect(db_path)
cursor = conn.cursor()

# 지역명 조회
cursor.execute("SELECT region_name FROM regions WHERE lawd_cd = ?", (lawd_cd,))
region_name = cursor.fetchone()
region_name = region_name[0] if region_name else "Unknown"

# 트랜잭션 수 조회
cursor.execute(
    "SELECT COUNT(*) FROM transactions WHERE lawd_cd = ? AND deal_ym = ?", 
    (lawd_cd, yyyymm)
)
tx_count = cursor.fetchone()[0]

# 수집 상태 조회
cursor.execute(
    """
    SELECT status, expected_total, fetched_rows, raw_items_count
    FROM ingestion_month_status 
    WHERE lawd_cd = ? AND yyyymm = ?
    """,
    (lawd_cd, yyyymm)
)
status_row = cursor.fetchone()

if status_row:
    status, expected, fetched, raw = status_row
else:
    status, expected, fetched, raw = "Unknown", 0, 0, 0

# 샘플 데이터 조회 (최대 5개)
cursor.execute(
    """
    SELECT apt_nm, umd_nm, deal_amount, exclu_use_ar, floor, build_year, deal_year, deal_month, deal_day
    FROM transactions
    WHERE lawd_cd = ? AND deal_ym = ?
    LIMIT 5
    """,
    (lawd_cd, yyyymm)
)
samples = cursor.fetchall()

# 결과 출력
print(f"Region: {region_name} ({lawd_cd})")
print(f"Period: {yyyymm}")
print(f"Status: {status}")
print(f"Expected: {expected}, Fetched: {fetched}, Raw: {raw}")
print(f"Transaction Count: {tx_count}")
print("\nSample Transactions:")
if samples:
    print(f"{'단지명':<30} {'동':<10} {'가격(만원)':<10} {'면적(㎡)':<10} {'층':<5} {'건축년도':<8} {'거래일자':<10}")
    print("-" * 90)
    for sample in samples:
        apt_nm, umd_nm, amount, area, floor, build_year, deal_year, deal_month, deal_day = sample
        date = f"{deal_year}.{deal_month:02d}.{deal_day:02d}"
        print(f"{apt_nm:<30} {umd_nm:<10} {amount:<10} {area:<10.2f} {floor:<5} {build_year:<8} {date:<10}")
else:
    print("No transactions found")

conn.close()
