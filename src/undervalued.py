# -*- coding: utf-8 -*-
import sqlite3
from datetime import datetime, timedelta


def get_recent_months(months=12, db_path=None):
    """
    최근 N개월의 YYYYMM 목록을 반환합니다.
    
    Args:
        months (int): 최근 몇 개월을 가져올지 지정
        db_path (str, optional): DB 경로. 지정하면 DB에 있는 월 목록을 기준으로 함
    """
    if db_path:
        # DB에서 사용 가능한 월 목록 가져오기
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute(
            "SELECT DISTINCT yyyymm FROM complex_monthly_stats ORDER BY yyyymm DESC LIMIT ?", 
            (months,)
        )
        available_months = [row[0] for row in cursor.fetchall()]
        conn.close()
        
        if available_months:
            return available_months
    
    # DB에 데이터가 없거나 DB 경로가 주어지지 않은 경우 현재 날짜 기준으로 계산
    now = datetime.now()
    months_list = []
    
    for i in range(months):
        # 현재 달에서 i개월 전의 날짜 계산
        past_date = now - timedelta(days=30*i)
        months_list.append(f"{past_date.year:04d}{past_date.month:02d}")
    
    return months_list


def find_undervalued_complexes(db_path, area_bucket=None, region_type='sgg', region_code=None, 
                               age_min=None, age_max=None, percentile=10, months=12, min_transactions=2):
    """저평가 단지를 탐색합니다.
    
    Args:
        db_path (str): DB 파일 경로
        area_bucket (str, optional): 면적 버킷 (LT59, B59, B84, B102, GT)
        region_type (str): 'sgg' (시군구) 또는 'umd' (읍면동)
        region_code (str, optional): 지역 코드 (없으면 전체 지역)
        age_min (int, optional): 최소 연식(연도)
        age_max (int, optional): 최대 연식(연도)
        percentile (int): 하위 몇 % 기준으로 저평가 판단 (기본값 10%)
        months (int): 최근 몇 개월 데이터 사용할지 (기본값 12개월)
        min_transactions (int): 최소 거래 건수 (기본값 2)
    
    Returns:
        list: 저평가 단지 목록
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    # 최근 months개월 목록 생성 (DB에서 가져오기)
    recent_months = get_recent_months(months, db_path)
    if not recent_months:
        print("데이터베이스에서 사용 가능한 월 데이터를 찾을 수 없습니다.")
        return []
    
    months_str = ",".join([f"'{m}'" for m in recent_months])
    
    # 지역 필터 쿼리 생성
    region_filter = ""
    if region_code:
        if region_type == 'sgg':
            region_filter = f"AND t.sgg_cd = '{region_code}'"
        else:
            region_filter = f"AND t.umd_cd = '{region_code}'"
    
    # 면적 필터 쿼리 생성
    area_filter = ""
    if area_bucket:
        area_filter = f"AND cms.area_bucket = '{area_bucket}'"
    
    # 연식 필터 쿼리 생성
    age_filter = ""
    current_year = datetime.now().year
    if age_min and age_max:
        build_year_max = current_year - age_min  # 2026년 - 5년 = 2021년 (5년 이하 = 2021년 이후)
        build_year_min = current_year - age_max  # 2026년 - 20년 = 2006년 (20년 이하 = 2006년 이후)
        age_filter = f"AND t.build_year BETWEEN {build_year_min} AND {build_year_max}"
    elif age_min:
        build_year_max = current_year - age_min
        age_filter = f"AND t.build_year <= {build_year_max}"
    elif age_max:
        build_year_min = current_year - age_max
        age_filter = f"AND t.build_year >= {build_year_min}"
    
    # 저평가 단지 쿼리
    # 1. 단지별로 최근 12개월 데이터 집계
    # 2. 동일 지역, 동일 면적 버킷, 연식 조건 내에서 중위 평당가 기준 정렬
    # 3. 하위 X% 단지 추출
    query = f"""
    WITH recent_data AS (
        -- 단지별 최근 데이터 집계
        SELECT 
            cms.apt_seq,
            MAX(t.apt_nm) AS apt_nm,
            MAX(t.umd_nm) AS umd_nm,
            MAX(t.sgg_cd) AS sgg_cd,
            MAX(t.umd_cd) AS umd_cd,
            MAX(t.build_year) AS build_year,
            cms.area_bucket,
            -- 집계 데이터
            AVG(cms.price_per_py) AS avg_price_per_py,
            AVG(cms.median_price) AS avg_median_price,
            SUM(cms.tx_count) AS total_tx_count
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE cms.yyyymm IN ({months_str})
        {region_filter}
        {area_filter}
        {age_filter}
        AND t.is_canceled = 0
        GROUP BY cms.apt_seq, cms.area_bucket
    ),
    -- 지역/면적별 랭킹 생성
    ranked_data AS (
        SELECT
            apt_seq,
            apt_nm,
            umd_nm,
            sgg_cd,
            umd_cd,
            build_year,
            area_bucket,
            avg_price_per_py,
            avg_median_price,
            total_tx_count,
            -- 지역, 면적 버킷 내에서 랭킹 생성
            RANK() OVER (
                PARTITION BY {region_type}_cd, area_bucket 
                ORDER BY avg_price_per_py ASC
            ) AS rank,
            COUNT(*) OVER (
                PARTITION BY {region_type}_cd, area_bucket
            ) AS total
        FROM recent_data
        WHERE total_tx_count >= {min_transactions}  -- 최소 거래 건수 조건
    )
    -- 하위 X% 추출
    SELECT
        apt_seq,
        apt_nm,
        umd_nm,
        sgg_cd,
        umd_cd,
        build_year,
        area_bucket,
        avg_price_per_py,
        avg_median_price,
        total_tx_count,
        rank,
        total,
        (CAST(rank AS FLOAT) / CAST(total AS FLOAT) * 100) AS percentile_rank
    FROM ranked_data
    WHERE (CAST(rank AS FLOAT) / CAST(total AS FLOAT) * 100) <= {percentile}
    ORDER BY percentile_rank ASC, area_bucket, avg_price_per_py ASC
    """
    
    results = []
    try:
        cur.execute(query)
        results = [dict(row) for row in cur.fetchall()]
    except sqlite3.Error as e:
        print(f"데이터베이스 오류: {e}")
    finally:
        conn.close()
    
    return results


def get_area_bucket_label(bucket):
    """면적 버킷 레이블을 반환합니다."""
    labels = {
        'LT59': '59㎡ 미만',
        'B59': '59㎡ 이상 84㎡ 미만',
        'B84': '84㎡ 이상 102㎡ 미만',
        'B102': '102㎡ 이상 135㎡ 미만',
        'GT': '135㎡ 이상'
    }
    return labels.get(bucket, bucket)


def print_undervalued_report(db_path, area_bucket=None, region_type='sgg', region_code=None, 
                             age_min=None, age_max=None, percentile=10, months=12, min_transactions=2):
    """저평가 단지 리포트를 출력합니다."""
    complexes = find_undervalued_complexes(
        db_path, area_bucket, region_type, region_code, age_min, age_max, percentile, months, min_transactions
    )
    
    if not complexes:
        print(f"조건에 맞는 저평가 단지를 찾을 수 없습니다.")
        return
    
    # 지역명 가져오기
    region_name = "전체 지역"
    if region_code and complexes:
        if region_type == 'sgg':
            region_name = f"{complexes[0]['umd_nm']} 일대"
        else:
            region_name = complexes[0]['umd_nm']
    
    # 면적 레이블
    area_label = "전체 면적" if not area_bucket else get_area_bucket_label(area_bucket)
    
    # 연식 범위
    age_range = ""
    if age_min and age_max:
        age_range = f"{age_min}년~{age_max}년 연식"
    elif age_min:
        age_range = f"{age_min}년 이상 연식"
    elif age_max:
        age_range = f"{age_max}년 이하 연식"
    else:
        age_range = "전체 연식"
    
    print(f"\n===== 저평가 단지 리포트 =====")
    print(f"지역: {region_name}")
    print(f"면적: {area_label}")
    print(f"연식: {age_range}")
    print(f"기준: 최근 {months}개월 중위 평당가 하위 {percentile}%")
    print(f"조건 만족 단지 수: {len(complexes)}개")
    print("=" * 70)
    
    # 테이블 헤더
    print(f"{'순위':<5} {'단지명':<30} {'지역':<10} {'면적':<15} {'연식':<6} {'평당가(만원)':<12} {'거래수':<5}")
    print("-" * 70)
    
    # 테이블 내용
    for i, complex in enumerate(complexes, 1):
        area_bucket_label = get_area_bucket_label(complex['area_bucket'])
        price_per_py_man = round(complex['avg_price_per_py'] / 10000, 1)  # 만원 단위로 변환
        print(f"{i:<5} {complex['apt_nm'][:28]:<30} {complex['umd_nm']:<10} "
              f"{area_bucket_label:<15} {complex['build_year']:<6} "
              f"{price_per_py_man:<12.1f} {complex['total_tx_count']:<5}")
    
    print("=" * 70)
    print(f"* 참고: 평당가 = 전용면적 기준 평당 가격 (만원)\n")