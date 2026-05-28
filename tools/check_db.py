import sqlite3
import sys
from pathlib import Path

def check_db(db_path):
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    # 트랜잭션 테이블 확인
    cur.execute("SELECT COUNT(*) FROM transactions")
    tx_count = cur.fetchone()[0]
    print(f"트랜잭션 수: {tx_count}")
    
    # 집계 테이블 확인
    cur.execute("SELECT COUNT(*) FROM complex_monthly_stats")
    stats_count = cur.fetchone()[0]
    print(f"월별 집계 수: {stats_count}")
    
    # 수집 월 확인
    cur.execute("SELECT DISTINCT yyyymm, COUNT(*) FROM complex_monthly_stats GROUP BY yyyymm")
    months = cur.fetchall()
    print(f"집계된 월:")
    for month in months:
        print(f"  - {month[0]}: {month[1]}건")
    
    # 면적 버킷별 데이터 수 확인
    cur.execute("SELECT area_bucket, COUNT(*) FROM complex_monthly_stats GROUP BY area_bucket")
    buckets = cur.fetchall()
    print(f"면적 버킷별 데이터:")
    for bucket in buckets:
        print(f"  - {bucket[0]}: {bucket[1]}건")
    
    # 단지 수 확인
    cur.execute("SELECT COUNT(DISTINCT apt_seq) FROM complex_monthly_stats")
    complex_count = cur.fetchone()[0]
    print(f"단지 수: {complex_count}")
    
    conn.close()

if __name__ == "__main__":
    repo_root = Path(__file__).resolve().parents[1]
    db_path = str(repo_root / "data" / "apt.db")
    if len(sys.argv) > 1:
        db_path = sys.argv[1]
    check_db(db_path)
