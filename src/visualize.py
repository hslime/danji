# -*- coding: utf-8 -*-
import os
import sqlite3
from datetime import datetime
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.font_manager as fm
from .utils import get_area_bucket_label, ensure_directory


def setup_korean_font():
    """한글 폰트 설정을 시도합니다."""
    try:
        # Windows/일반 환경에서 자주 쓰는 한글 폰트 우선순위
        candidates = [
            "Malgun Gothic",
            "맑은 고딕",
            "NanumGothic",
            "나눔고딕",
            "Gulim",
            "굴림",
            "Dotum",
            "돋움",
            "Batang",
            "바탕",
        ]
        installed = {font.name for font in fm.fontManager.ttflist}

        for font_name in candidates:
            if font_name in installed:
                plt.rcParams["font.family"] = font_name
                plt.rcParams["axes.unicode_minus"] = False
                return True
    except Exception as e:
        print(f"한글 폰트 설정 중 오류: {e}")
    
    return False


def visualize_price_trend(db_path, region_code=None, area_bucket=None, 
                          start_yyyymm=None, end_yyyymm=None, export_path=None):
    """월별 평당가 추세 그래프를 생성합니다.
    
    Args:
        db_path (str): 데이터베이스 파일 경로
        region_code (str, optional): 지역 코드 필터 (sgg_cd)
        area_bucket (str, optional): 면적 버킷 필터 (LT59, B59, B84, B102, GT)
        start_yyyymm (str, optional): 시작 년월 (YYYYMM)
        end_yyyymm (str, optional): 종료 년월 (YYYYMM)
        export_path (str, optional): 이미지 저장 경로 (없으면 화면 출력)
    
    Returns:
        dict: 그래프 생성 결과 정보
    """
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    
    # 필터 조건 설정
    region_filter = f"AND t.sgg_cd = '{region_code}'" if region_code else ""
    area_filter = f"AND cms.area_bucket = '{area_bucket}'" if area_bucket else ""
    
    # 기간 필터 설정
    date_filter = ""
    if start_yyyymm and end_yyyymm:
        date_filter = f"AND cms.yyyymm BETWEEN '{start_yyyymm}' AND '{end_yyyymm}'"
    elif start_yyyymm:
        date_filter = f"AND cms.yyyymm >= '{start_yyyymm}'"
    elif end_yyyymm:
        date_filter = f"AND cms.yyyymm <= '{end_yyyymm}'"
    
    # 지역명 가져오기
    region_name = "전체 지역"
    if region_code:
        cur = conn.cursor()
        cur.execute(
            "SELECT DISTINCT umd_nm FROM transactions WHERE sgg_cd = ? LIMIT 1",
            (region_code,)
        )
        result = cur.fetchone()
        if result:
            region_name = f"{result['umd_nm']} 일대"
    
    # 데이터 조회
    sql = f"""
        SELECT 
            cms.yyyymm,
            cms.area_bucket,
            AVG(cms.price_per_py) AS avg_price_per_py,
            SUM(cms.tx_count) AS total_tx_count
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE 1=1
        {region_filter}
        {area_filter}
        {date_filter}
        GROUP BY cms.yyyymm, cms.area_bucket
        ORDER BY cms.yyyymm, cms.area_bucket
    """
    
    df = pd.read_sql_query(sql, conn)
    
    if df.empty:
        conn.close()
        return {"error": "no_data", "message": "시각화할 데이터가 없습니다."}
    
    # 한글 폰트 설정
    has_korean_font = setup_korean_font()
    
    # 면적 버킷별 레이블 매핑
    df['area_bucket_label'] = df['area_bucket'].apply(get_area_bucket_label)
    
    # 만원 단위로 변환
    df['price_man'] = df['avg_price_per_py'] / 10000
    
    # 데이터 포맷 및 정렬
    df['yyyymm_date'] = pd.to_datetime(df['yyyymm'], format='%Y%m')
    df.sort_values('yyyymm_date', inplace=True)
    
    # 그래프 생성
    plt.figure(figsize=(12, 7))
    
    # 면적 버킷별 추세선
    for bucket, group in df.groupby('area_bucket'):
        bucket_label = get_area_bucket_label(bucket)
        plt.plot(
            group['yyyymm_date'], 
            group['price_man'], 
            marker='o', 
            linestyle='-', 
            label=bucket_label
        )
    
    # 그래프 제목 및 레이블 설정
    area_label = "전체 면적" if not area_bucket else get_area_bucket_label(area_bucket)
    plt.title(f"{region_name} {area_label} 평당가 추세", fontsize=16)
    plt.xlabel('년월', fontsize=12)
    plt.ylabel('평당가 (만원)', fontsize=12)
    plt.grid(True, linestyle='--', alpha=0.7)
    plt.legend(title='면적 구분', loc='upper left')
    
    # x축 간격 및 포맷 조정
    plt.xticks(rotation=45)
    
    # 그래프 여백 조정
    plt.tight_layout()
    
    # 결과 저장 또는 표시
    if export_path:
        export_dir = os.path.dirname(os.path.abspath(export_path))
        ensure_directory(export_dir)
        plt.savefig(export_path, dpi=300, bbox_inches='tight')
        plt.close()
    else:
        plt.show()
    
    conn.close()
    
    return {
        "region": region_name,
        "area": area_label,
        "data_points": len(df),
        "min_date": df['yyyymm_date'].min().strftime('%Y%m'),
        "max_date": df['yyyymm_date'].max().strftime('%Y%m'),
        "has_korean_font": has_korean_font
    }


def visualize_complex_comparison(db_path, complex_ids, yyyymm=None, export_path=None):
    """단지별 가격 비교 막대 그래프를 생성합니다.
    
    Args:
        db_path (str): 데이터베이스 파일 경로
        complex_ids (list): 비교할 단지 ID 리스트 (apt_seq)
        yyyymm (str, optional): 비교할 년월 (YYYYMM, 없으면 최신 데이터)
        export_path (str, optional): 이미지 저장 경로 (없으면 화면 출력)
    
    Returns:
        dict: 그래프 생성 결과 정보
    """
    conn = sqlite3.connect(db_path)
    
    # 단지 ID 리스트가 없으면 에러 반환
    if not complex_ids or len(complex_ids) == 0:
        conn.close()
        return {"error": "invalid_input", "message": "비교할 단지 ID가 필요합니다."}
    
    # complex_ids를 문자열로 변환하여 SQL 쿼리에 사용할 형태로 만듦
    complex_ids_str = ", ".join([f"'{cid}'" for cid in complex_ids])
    
    # 비교할 년월 설정 (없으면 가장 최근 데이터)
    target_yyyymm = yyyymm
    if not target_yyyymm:
        cur = conn.cursor()
        cur.execute("SELECT MAX(yyyymm) AS max_yyyymm FROM complex_monthly_stats")
        result = cur.fetchone()
        if result and result[0]:
            target_yyyymm = result[0]
        else:
            conn.close()
            return {"error": "no_data", "message": "데이터가 없습니다."}
    
    # 데이터 조회
    sql = f"""
        SELECT 
            cms.apt_seq,
            t.apt_nm,
            t.umd_nm,
            cms.area_bucket,
            t.build_year,
            cms.price_per_py,
            cms.tx_count
        FROM complex_monthly_stats cms
        JOIN transactions t ON cms.apt_seq = t.apt_seq AND cms.yyyymm = t.deal_ym
        WHERE cms.apt_seq IN ({complex_ids_str})
        AND cms.yyyymm = '{target_yyyymm}'
        GROUP BY cms.apt_seq, cms.area_bucket
        ORDER BY cms.area_bucket, cms.price_per_py DESC
    """
    
    df = pd.read_sql_query(sql, conn)
    
    if df.empty:
        conn.close()
        return {"error": "no_data", "message": "비교할 데이터가 없습니다."}
    
    # 한글 폰트 설정
    has_korean_font = setup_korean_font()
    
    # 면적 버킷별 레이블 매핑
    df['area_bucket_label'] = df['area_bucket'].apply(get_area_bucket_label)
    
    # 만원 단위로 변환
    df['price_man'] = df['price_per_py'] / 10000
    
    # 그래프 생성
    plt.figure(figsize=(14, 8))
    
    # 면적 버킷별로 그래프 생성
    for bucket, group in df.groupby('area_bucket'):
        bucket_label = get_area_bucket_label(bucket)
        
        # 서브플롯 생성
        plt.subplot(1, len(df['area_bucket'].unique()), df['area_bucket'].unique().tolist().index(bucket) + 1)
        
        # 단지명과 지역명 결합
        group['display_name'] = group['apt_nm'] + '\n(' + group['umd_nm'] + ')'
        
        # 막대 그래프 생성
        bars = plt.bar(
            group['display_name'], 
            group['price_man'], 
            color='skyblue', 
            alpha=0.7
        )
        
        # 막대 위에 가격 표시
        for bar in bars:
            height = bar.get_height()
            plt.text(
                bar.get_x() + bar.get_width() / 2.,
                height + 0.1,
                f'{height:.1f}',
                ha='center', 
                va='bottom',
                fontsize=9
            )
        
        # 그래프 제목 및 레이블 설정
        plt.title(f"{bucket_label} 평당가 비교", fontsize=14)
        plt.ylabel('평당가 (만원)', fontsize=12)
        plt.xticks(rotation=45, fontsize=10, ha='right')
        plt.grid(True, linestyle='--', alpha=0.3, axis='y')
        
        # Y축 범위 조정 (0부터 최대값보다 약간 위까지)
        max_price = group['price_man'].max()
        plt.ylim(0, max_price * 1.2)
    
    # 그래프 제목 및 레이블 설정
    plt.suptitle(f"{target_yyyymm} 단지별 평당가 비교", fontsize=16)
    
    # 그래프 여백 조정
    plt.tight_layout(rect=[0, 0, 1, 0.95])
    
    # 결과 저장 또는 표시
    if export_path:
        export_dir = os.path.dirname(os.path.abspath(export_path))
        ensure_directory(export_dir)
        plt.savefig(export_path, dpi=300, bbox_inches='tight')
        plt.close()
    else:
        plt.show()
    
    conn.close()
    
    return {
        "month": target_yyyymm,
        "complex_count": len(df['apt_seq'].unique()),
        "area_buckets": list(df['area_bucket'].unique()),
        "has_korean_font": has_korean_font
    }
