import sqlite3
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repo_root))

from src.undervalued import find_undervalued_complexes

def debug_undervalued(db_path):
    print("=== 데이터베이스 기본 정보 ===")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # 트랜잭션 테이블 확인
    cursor.execute("SELECT COUNT(*) FROM transactions")
    tx_count = cursor.fetchone()[0]
    print(f"Transactions: {tx_count}")
    
    # 집계 테이블 확인
    cursor.execute("SELECT COUNT(*) FROM complex_monthly_stats")
    stats_count = cursor.fetchone()[0]
    print(f"Monthly stats: {stats_count}")
    
    # 면적 버킷별 데이터 수 확인
    cursor.execute("SELECT area_bucket, COUNT(*) FROM complex_monthly_stats GROUP BY area_bucket")
    buckets = cursor.fetchall()
    print(f"Area buckets:")
    for bucket in buckets:
        print(f"  - {bucket[0]}: {bucket[1]}")
    
    conn.close()
    
    # 저평가 탐색 문제 디버깅
    print("\n=== 저평가 탐색 디버깅 ===")
    
    # 지역 코드 확인
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT sgg_cd FROM transactions LIMIT 5")
    sgg_codes = cursor.fetchall()
    print(f"Available region codes (sample):")
    for code in sgg_codes:
        print(f"  - {code[0]}")
    
    # 낮은 백분위수로 시도
    print("\nTrying with higher percentile (50%):")
    results = find_undervalued_complexes(db_path, percentile=50)
    print(f"Found {len(results)} complexes with 50% percentile")
    
    # 낮은 거래수 기준으로 시도
    print("\nChecking raw query results:")
    query = """
    WITH recent_data AS (
        SELECT 
            cms.apt_seq,
            MAX(t.apt_nm) AS apt_nm,
            MAX(t.umd_nm) AS umd_nm,
            MAX(t.sgg_cd) AS sgg_cd,
            cms.area_bucket,
            AVG(cms.price_per_py) AS avg_price_per_py,
            SUM(cms.tx_count) AS total_tx_count
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        GROUP BY cms.apt_seq, cms.area_bucket
    )
    SELECT COUNT(*) FROM recent_data WHERE total_tx_count >= 3
    """
    cursor.execute(query)
    count = cursor.fetchone()[0]
    print(f"Complexes with 3+ transactions: {count}")
    
    # 결과가 있으면 출력
    if results:
        print("\nSample results:")
        for i, result in enumerate(results[:3], 1):
            print(f"{i}. {result['apt_nm']} (Area: {result['area_bucket']}, Price per py: {result['avg_price_per_py']})")
    else:
        # 결과가 없으면 구체적인 원인 파악
        query = """
        WITH recent_data AS (
            SELECT 
                cms.apt_seq,
                MAX(t.apt_nm) AS apt_nm,
                cms.area_bucket,
                COUNT(DISTINCT t.sgg_cd) AS region_count,
                AVG(cms.price_per_py) AS avg_price_per_py
            FROM complex_monthly_stats cms
            JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
            GROUP BY cms.apt_seq, cms.area_bucket
        )
        SELECT
            COUNT(*) AS total_complexes,
            SUM(CASE WHEN region_count = 1 THEN 1 ELSE 0 END) AS single_region_complexes
        FROM recent_data
        """
        cursor.execute(query)
        counts = cursor.fetchone()
        print(f"\nDiagnostics:")
        print(f"Total complexes in monthly stats: {counts[0]}")
        print(f"Complexes in single region: {counts[1]}")
    
    conn.close()

if __name__ == "__main__":
    db_path = str(repo_root / "data" / "apt.db")
    debug_undervalued(db_path)
