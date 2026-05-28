# -*- coding: utf-8 -*-
import os
import sqlite3
from datetime import datetime
from statistics import mean, stdev

from .utils import get_area_bucket_label, format_number, ensure_directory


def generate_monthly_report(db_path, yyyymm, region_code=None, 
                            area_bucket=None, top_n=10, export_path=None):
    """월별 집계 검증 리포트를 생성합니다.
    
    Args:
        db_path (str): 데이터베이스 파일 경로
        yyyymm (str): 검증할 년월 (YYYYMM 형식)
        region_code (str, optional): 지역 코드 필터 (sgg_cd)
        area_bucket (str, optional): 면적 버킷 필터
        top_n (int): 상위/하위 몇 개 단지를 출력할지 (기본값: 10)
        export_path (str, optional): 리포트를 파일로 저장할 경로 (없으면 콘솔 출력)
        
    Returns:
        dict: 리포트 결과 요약
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    # 기본 필터 조건
    region_filter = ""
    if region_code:
        region_filter = f"AND t.sgg_cd = '{region_code}'"
    
    area_filter = ""
    if area_bucket:
        area_filter = f"AND cms.area_bucket = '{area_bucket}'"
    
    # 지역명 가져오기
    region_name = "전체 지역"
    if region_code:
        cur.execute(
            "SELECT DISTINCT umd_nm FROM transactions WHERE sgg_cd = ? LIMIT 1", 
            (region_code,)
        )
        result = cur.fetchone()
        if result:
            region_name = f"{result['umd_nm']} 일대"
    
    # 면적 레이블
    area_label = "전체 면적" if not area_bucket else get_area_bucket_label(area_bucket)
    
    # 기본 통계 조회
    cur.execute(f"""
        SELECT
            COUNT(DISTINCT cms.apt_seq) AS complex_count,
            SUM(cms.tx_count) AS total_transactions,
            AVG(cms.price_per_py) AS avg_price_per_py,
            MIN(cms.price_per_py) AS min_price_per_py,
            MAX(cms.price_per_py) AS max_price_per_py
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE cms.yyyymm = ?
        {region_filter}
        {area_filter}
    """, (yyyymm,))
    
    stats = cur.fetchone()
    if not stats or stats['complex_count'] == 0:
        conn.close()
        msg = f"해당 월({yyyymm})에 데이터가 없습니다."
        if export_path:
            with open(export_path, 'w', encoding='utf-8') as f:
                f.write(msg)
        else:
            print(msg)
        return {"error": "no_data"}
    
    # 상위 N개 단지 (평당가 기준)
    cur.execute(f"""
        SELECT
            t.apt_nm,
            t.umd_nm,
            cms.area_bucket,
            t.build_year,
            cms.tx_count,
            cms.price_per_py,
            cms.avg_price,
            cms.median_price
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE cms.yyyymm = ?
        {region_filter}
        {area_filter}
        AND cms.tx_count >= 2  -- 최소 2건 이상 거래가 있는 단지만
        GROUP BY cms.apt_seq, cms.area_bucket
        ORDER BY cms.price_per_py DESC
        LIMIT ?
    """, (yyyymm, top_n))
    
    top_complexes = cur.fetchall()
    
    # 하위 N개 단지 (평당가 기준)
    cur.execute(f"""
        SELECT
            t.apt_nm,
            t.umd_nm,
            cms.area_bucket,
            t.build_year,
            cms.tx_count,
            cms.price_per_py,
            cms.avg_price,
            cms.median_price
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE cms.yyyymm = ?
        {region_filter}
        {area_filter}
        AND cms.tx_count >= 2  -- 최소 2건 이상 거래가 있는 단지만
        GROUP BY cms.apt_seq, cms.area_bucket
        ORDER BY cms.price_per_py ASC
        LIMIT ?
    """, (yyyymm, top_n))
    
    bottom_complexes = cur.fetchall()
    
    # 면적 버킷별 통계
    cur.execute(f"""
        SELECT
            cms.area_bucket,
            COUNT(DISTINCT cms.apt_seq) AS complex_count,
            SUM(cms.tx_count) AS tx_count,
            AVG(cms.price_per_py) AS avg_price_per_py,
            MIN(cms.price_per_py) AS min_price_per_py,
            MAX(cms.price_per_py) AS max_price_per_py
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE cms.yyyymm = ?
        {region_filter}
        GROUP BY cms.area_bucket
        ORDER BY cms.area_bucket
    """, (yyyymm,))
    
    area_stats = cur.fetchall()
    
    # 출력 버퍼
    output = []
    
    # 리포트 헤더
    output.append(f"===== {yyyymm} 월별 집계 검증 리포트 =====")
    output.append(f"지역: {region_name}")
    output.append(f"면적: {area_label}")
    output.append(f"데이터 기준일: {datetime.now().strftime('%Y-%m-%d')}")
    output.append("\n")
    
    # 기본 통계
    output.append("## 1. 기본 통계")
    output.append(f"- 단지 수: {stats['complex_count']:,}개")
    output.append(f"- 총 거래 건수: {stats['total_transactions']:,}건")
    output.append(f"- 평균 평당가: {stats['avg_price_per_py']/10000:.1f}만원")
    output.append(f"- 최저 평당가: {stats['min_price_per_py']/10000:.1f}만원")
    output.append(f"- 최고 평당가: {stats['max_price_per_py']/10000:.1f}만원")
    output.append(f"- 평당가 범위: {(stats['max_price_per_py'] - stats['min_price_per_py'])/10000:.1f}만원")
    output.append("\n")
    
    # 면적 버킷별 통계
    output.append("## 2. 면적 버킷별 통계")
    output.append(f"{'면적 버킷':<20} {'단지 수':<8} {'거래 수':<8} {'평균 평당가(만원)':<15} {'최저 평당가':<10} {'최고 평당가':<10}")
    output.append("-" * 80)
    
    for stat in area_stats:
        area_bucket_label = get_area_bucket_label(stat['area_bucket'])
        output.append(f"{area_bucket_label:<20} {stat['complex_count']:<8} {stat['tx_count']:<8} "
                     f"{stat['avg_price_per_py']/10000:<15.1f} {stat['min_price_per_py']/10000:<10.1f} "
                     f"{stat['max_price_per_py']/10000:<10.1f}")
    
    output.append("\n")
    
    # 상위 단지
    output.append(f"## 3. 평당가 상위 {top_n}개 단지")
    output.append(f"{'단지명':<30} {'지역':<10} {'면적':<20} {'연식':<6} {'거래수':<6} {'평당가(만원)':<12}")
    output.append("-" * 90)
    
    for complex in top_complexes:
        area_bucket_label = get_area_bucket_label(complex['area_bucket'])
        output.append(f"{complex['apt_nm'][:28]:<30} {complex['umd_nm']:<10} "
                     f"{area_bucket_label:<20} {complex['build_year']:<6} "
                     f"{complex['tx_count']:<6} {complex['price_per_py']/10000:<12.1f}")
    
    output.append("\n")
    
    # 하위 단지
    output.append(f"## 4. 평당가 하위 {top_n}개 단지")
    output.append(f"{'단지명':<30} {'지역':<10} {'면적':<20} {'연식':<6} {'거래수':<6} {'평당가(만원)':<12}")
    output.append("-" * 90)
    
    for complex in bottom_complexes:
        area_bucket_label = get_area_bucket_label(complex['area_bucket'])
        output.append(f"{complex['apt_nm'][:28]:<30} {complex['umd_nm']:<10} "
                     f"{area_bucket_label:<20} {complex['build_year']:<6} "
                     f"{complex['tx_count']:<6} {complex['price_per_py']/10000:<12.1f}")
    
    # 결과 출력 또는 파일 저장
    report_text = "\n".join(output)
    
    if export_path:
        os.makedirs(os.path.dirname(os.path.abspath(export_path)), exist_ok=True)
        with open(export_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
    else:
        print(report_text)
    
    conn.close()
    
    return {
        "region": region_name,
        "area": area_label,
        "yyyymm": yyyymm,
        "complex_count": stats['complex_count'],
        "transaction_count": stats['total_transactions'],
        "avg_price_per_py": stats['avg_price_per_py']
    }


def detect_outliers(db_path, yyyymm, region_code=None, z_score_threshold=3.0, export_path=None):
    """월별 데이터에서 이상치(outlier)를 탐지합니다.
    
    Args:
        db_path (str): 데이터베이스 파일 경로
        yyyymm (str): 검증할 년월 (YYYYMM 형식)
        region_code (str, optional): 지역 코드 필터 (sgg_cd)
        z_score_threshold (float): 이상치로 판단할 Z-Score 임계값 (기본값: 3.0)
        export_path (str, optional): 리포트를 파일로 저장할 경로 (없으면 콘솔 출력)
        
    Returns:
        dict: 이상치 탐지 결과 요약
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    
    # 기본 필터 조건
    region_filter = ""
    if region_code:
        region_filter = f"AND t.sgg_cd = '{region_code}'"
    
    # 지역명 가져오기
    region_name = "전체 지역"
    if region_code:
        cur.execute(
            "SELECT DISTINCT umd_nm FROM transactions WHERE sgg_cd = ? LIMIT 1", 
            (region_code,)
        )
        result = cur.fetchone()
        if result:
            region_name = f"{result['umd_nm']} 일대"
    
    # 면적 버킷별로 데이터 가져오기
    cur.execute(f"""
        SELECT
            cms.area_bucket,
            t.apt_nm,
            t.umd_nm,
            t.apt_seq,
            t.build_year,
            cms.tx_count,
            cms.price_per_py
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE cms.yyyymm = ?
        {region_filter}
        AND cms.tx_count >= 2  -- 최소 2건 이상 거래가 있는 단지만
        GROUP BY cms.apt_seq, cms.area_bucket
    """, (yyyymm,))
    
    all_data = cur.fetchall()
    
    if not all_data:
        conn.close()
        msg = f"해당 월({yyyymm})에 데이터가 없거나 충분하지 않습니다."
        if export_path:
            with open(export_path, 'w', encoding='utf-8') as f:
                f.write(msg)
        else:
            print(msg)
        return {"error": "no_data"}
    
    # 면적 버킷별로 데이터 분리
    data_by_bucket = {}
    for row in all_data:
        bucket = row['area_bucket']
        if bucket not in data_by_bucket:
            data_by_bucket[bucket] = []
        data_by_bucket[bucket].append(dict(row))
    
    # 면적 버킷별로 이상치 탐지
    outliers = []
    
    for bucket, data in data_by_bucket.items():
        if len(data) < 5:  # 통계적으로 의미있으려면 최소 5개 이상 필요
            continue
        
        # 평당가 평균 및 표준편차 계산
        prices = [d['price_per_py'] for d in data]
        avg_price = mean(prices)
        std_price = stdev(prices) if len(prices) > 1 else 0
        
        if std_price == 0:
            continue
        
        # Z-Score 계산 및 이상치 탐지
        for d in data:
            z_score = (d['price_per_py'] - avg_price) / std_price
            if abs(z_score) > z_score_threshold:
                d['z_score'] = z_score
                d['avg_bucket_price'] = avg_price
                d['std_bucket_price'] = std_price
                outliers.append(d)
    
    # 출력 버퍼
    output = []
    
    # 리포트 헤더
    output.append(f"===== {yyyymm} 이상치(Outlier) 탐지 리포트 =====")
    output.append(f"지역: {region_name}")
    output.append(f"기준: Z-Score > {z_score_threshold} (절대값)")
    output.append(f"데이터 기준일: {datetime.now().strftime('%Y-%m-%d')}")
    output.append("\n")
    
    # 이상치 요약
    output.append("## 1. 이상치 탐지 요약")
    output.append(f"- 분석 단지 수: {len(all_data):,}개")
    output.append(f"- 이상치 탐지 수: {len(outliers):,}개 ({len(outliers)/len(all_data)*100:.1f}%)")
    output.append("\n")
    
    # 이상치 목록
    if outliers:
        output.append("## 2. 이상치 목록")
        output.append(f"{'단지명':<30} {'지역':<10} {'면적':<20} {'연식':<6} {'평당가(만원)':<12} {'Z-Score':<10} {'편차(만원)':<12}")
        output.append("-" * 100)
        
        # Z-Score 기준 내림차순 정렬
        outliers.sort(key=lambda x: abs(x['z_score']), reverse=True)
        
        for outlier in outliers:
            area_bucket_label = get_area_bucket_label(outlier['area_bucket'])
            deviation = outlier['price_per_py'] - outlier['avg_bucket_price']
            output.append(f"{outlier['apt_nm'][:28]:<30} {outlier['umd_nm']:<10} "
                         f"{area_bucket_label:<20} {outlier['build_year']:<6} "
                         f"{outlier['price_per_py']/10000:<12.1f} {outlier['z_score']:+.2f} "
                         f"{deviation/10000:+.1f}")
    else:
        output.append("## 2. 이상치 목록")
        output.append("탐지된 이상치가 없습니다.")
    
    # 면적 버킷별 분포
    output.append("\n")
    output.append("## 3. 면적 버킷별 분포")
    output.append(f"{'면적 버킷':<20} {'단지 수':<8} {'평균 평당가(만원)':<15} {'표준편차':<10} {'최저 평당가':<10} {'최고 평당가':<10}")
    output.append("-" * 80)
    
    for bucket, data in data_by_bucket.items():
        if len(data) < 2:
            continue
            
        prices = [d['price_per_py'] for d in data]
        area_bucket_label = get_area_bucket_label(bucket)
        output.append(f"{area_bucket_label:<20} {len(data):<8} "
                     f"{mean(prices)/10000:<15.1f} {stdev(prices)/10000:<10.1f} "
                     f"{min(prices)/10000:<10.1f} {max(prices)/10000:<10.1f}")
    
    # 결과 출력 또는 파일 저장
    report_text = "\n".join(output)
    
    if export_path:
        os.makedirs(os.path.dirname(os.path.abspath(export_path)), exist_ok=True)
        with open(export_path, 'w', encoding='utf-8') as f:
            f.write(report_text)
    else:
        print(report_text)
    
    conn.close()
    
    return {
        "region": region_name,
        "yyyymm": yyyymm,
        "total_complexes": len(all_data),
        "outlier_count": len(outliers),
        "outlier_ratio": len(outliers)/len(all_data) if all_data else 0
    }