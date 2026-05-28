# -*- coding: utf-8 -*-
# -*- coding: utf-8 -*-
import argparse
import os
import sys
import json
from typing import List, Dict, Any

from .config import load_config
from .db import connect, init_schema
from .ingest import ingest_range, month_range
from .undervalued import print_undervalued_report
from .report import generate_monthly_report, detect_outliers
from .utils import setup_console_encoding
from .visualize import visualize_price_trend, visualize_complex_comparison
from .regions import RegionManager, init_region_data
from .complexes import ComplexManager, init_complexes
from .geocoding import batch_geocode_complexes
from .stations import import_stations_csv, rebuild_complex_nearest_station, get_station_status
from .schools import import_schools_csv, rebuild_complex_nearest_school, get_school_status
from .ingest import ingest_villa_range, ingest_house_range
from .buildings import BuildingManager, init_buildings
from .geocoding import batch_geocode_complexes as _batch_geocode


def build_parser(config):
    parser = argparse.ArgumentParser(description="Sisyphus CLI")
    parser.add_argument("--debug", action="store_true", help="Show debugging information")
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest = subparsers.add_parser("ingest", help="Ingest apartment trade data")
    ingest.add_argument("--lawd-cd", default=config["default_lawd_cd"])
    ingest.add_argument("--start-yyyymm", default=config["default_start_yyyymm"])
    ingest.add_argument("--end-yyyymm", default=config["default_end_yyyymm"])
    ingest.add_argument("--raw-xml", choices=["keep", "drop"], default=config["default_raw_xml"])
    ingest.add_argument("--db-path", default=config["default_db_path"])
    ingest.add_argument("--num-of-rows", type=int, default=config["default_num_of_rows"])
    ingest.add_argument("--overwrite", action="store_true",
                        help="Re-fetch even if month already collected successfully (default: skip)")

    agg = subparsers.add_parser("aggregate", help="Aggregate monthly stats")
    agg.add_argument("--start-yyyymm", default=config["default_start_yyyymm"])
    agg.add_argument("--end-yyyymm", default=config["default_end_yyyymm"])
    agg.add_argument("--db-path", default=config["default_db_path"])
    
    # 저평가 탐색 명령 추가
    underval = subparsers.add_parser("undervalued", help="Find undervalued apartment complexes")
    underval.add_argument("--db-path", default=config["default_db_path"])
    underval.add_argument("--area-bucket", choices=["LT59", "B59", "B84", "B102", "GT"], 
                          help="Area bucket filter")
    underval.add_argument("--region-type", choices=["sgg", "umd"], default="sgg",
                          help="Region type: sgg (시군구) or umd (읍면동)")
    underval.add_argument("--region-code", help="Region code (sgg_cd or umd_cd)")
    underval.add_argument("--age-min", type=int, help="Minimum age in years")
    underval.add_argument("--age-max", type=int, help="Maximum age in years")
    underval.add_argument("--percentile", type=int, default=10, 
                          help="Percentile threshold for undervalued (default: 10)")
    underval.add_argument("--months", type=int, default=12,
                          help="Number of recent months to analyze (default: 12)")
    underval.add_argument("--min-transactions", type=int, default=2,
                          help="Minimum transaction count for complexes (default: 2)")
    
    # 월별 집계 검증 리포트 명령 추가
    report = subparsers.add_parser("report", help="Generate monthly stats verification report")
    report.add_argument("yyyymm", help="Year and month to analyze (YYYYMM format)")
    report.add_argument("--db-path", default=config["default_db_path"])
    report.add_argument("--region-code", help="Region code filter (sgg_cd)")
    report.add_argument("--area-bucket", choices=["LT59", "B59", "B84", "B102", "GT"], 
                        help="Area bucket filter")
    report.add_argument("--top-n", type=int, default=10,
                        help="Number of top/bottom complexes to show (default: 10)")
    report.add_argument("--export", help="Export report to file path")
    
    # 이상치 탐지 명령 추가
    outlier = subparsers.add_parser("outliers", help="Detect outliers in monthly data")
    outlier.add_argument("yyyymm", help="Year and month to analyze (YYYYMM format)")
    outlier.add_argument("--db-path", default=config["default_db_path"])
    outlier.add_argument("--region-code", help="Region code filter (sgg_cd)")
    outlier.add_argument("--z-score", type=float, default=3.0,
                         help="Z-score threshold for outlier detection (default: 3.0)")
    outlier.add_argument("--export", help="Export report to file path")
    
    # 추세 그래프 명령 추가
    trend = subparsers.add_parser("trend", help="Generate price trend visualization")
    trend.add_argument("--db-path", default=config["default_db_path"])
    trend.add_argument("--region-code", help="Region code filter (sgg_cd)")
    trend.add_argument("--area-bucket", choices=["LT59", "B59", "B84", "B102", "GT"], 
                       help="Area bucket filter")
    trend.add_argument("--start-yyyymm", help="Start year and month (YYYYMM format)")
    trend.add_argument("--end-yyyymm", help="End year and month (YYYYMM format)")
    trend.add_argument("--export", help="Export chart to image file path")
    
    # 단지 비교 명령 추가
    compare = subparsers.add_parser("compare", help="Compare apartment complexes")
    compare.add_argument("complex_ids", nargs="+", help="Complex IDs (apt_seq) to compare")
    compare.add_argument("--db-path", default=config["default_db_path"])
    compare.add_argument("--yyyymm", help="Year and month for comparison (default: latest)")
    compare.add_argument("--export", help="Export chart to image file path")
    
    # 지역 관리 명령 추가
    regions = subparsers.add_parser("regions", help="Manage regions data")
    regions_sub = regions.add_subparsers(dest="regions_cmd", required=True)
    
    # 지역 초기화 명령
    regions_init = regions_sub.add_parser("init", help="Initialize regions data from CSV")
    regions_init.add_argument("--db-path", default=config["default_db_path"])
    regions_init.add_argument("--csv-path", default="data/regions_code.csv", help="CSV file path")
    regions_init.add_argument("--overwrite", action="store_true", help="Overwrite existing data")
    
    # 지역 목록 조회 명령
    regions_list = regions_sub.add_parser("list", help="List regions")
    regions_list.add_argument("--db-path", default=config["default_db_path"])
    regions_list.add_argument("--type", choices=["CITY", "DISTRICT"], help="Filter by region type")
    regions_list.add_argument("--active-only", action="store_true", help="Show only active regions")
    
    # 지역 검색 명령
    regions_search = regions_sub.add_parser("search", help="Search regions")
    regions_search.add_argument("query", help="Search query")
    regions_search.add_argument("--db-path", default=config["default_db_path"])
    
    # 지역 활성화 명령
    regions_activate = regions_sub.add_parser("activate", help="Activate region(s)")
    regions_activate.add_argument("codes", nargs="+", help="Region code(s) to activate")
    regions_activate.add_argument("--db-path", default=config["default_db_path"])
    
    # 지역 비활성화 명령
    regions_deactivate = regions_sub.add_parser("deactivate", help="Deactivate region(s)")
    regions_deactivate.add_argument("codes", nargs="+", help="Region code(s) to deactivate")
    regions_deactivate.add_argument("--db-path", default=config["default_db_path"])
    
    # 지역 현황 조회 명령
    regions_status = regions_sub.add_parser("status", help="Show regions data status")
    regions_status.add_argument("--db-path", default=config["default_db_path"])
    regions_status.add_argument("--active-only", action="store_true", help="Show only active regions")
    
    # 일괄 수집 명령 추가
    batch = subparsers.add_parser("batch-ingest", help="Batch ingest data for multiple regions")
    batch.add_argument("--db-path", default=config["default_db_path"])
    batch.add_argument("--start-yyyymm", default=config["default_start_yyyymm"])
    batch.add_argument("--end-yyyymm", default=config["default_end_yyyymm"])
    batch.add_argument("--raw-xml", choices=["keep", "drop"], default=config["default_raw_xml"])
    batch.add_argument("--num-of-rows", type=int, default=config["default_num_of_rows"])
    batch.add_argument("--regions", nargs="+", help="Specific region codes to process (default: active regions)")
    batch.add_argument("--continue-on-error", action="store_true",
                       help="Continue to next region on error (default: stop on first error)")
    batch.add_argument("--overwrite", action="store_true",
                       help="Re-fetch even if month already collected successfully (default: skip)")
    
    # 단지 관리 명령 추가
    complexes = subparsers.add_parser("complexes", help="Manage apartment complex data")
    complexes_sub = complexes.add_subparsers(dest="complexes_cmd", required=True)
    
    # 단지 정보 초기화 명령
    complexes_init = complexes_sub.add_parser("init", help="Initialize complex data from transactions")
    complexes_init.add_argument("--db-path", default=config["default_db_path"])
    complexes_init.add_argument("--min-transactions", type=int, default=5, 
                               help="Minimum transaction count for complexes (default: 5)")
    
    # 단지 목록 조회 명령
    complexes_list = complexes_sub.add_parser("list", help="List complexes")
    complexes_list.add_argument("--db-path", default=config["default_db_path"])
    complexes_list.add_argument("--region-code", help="Filter by region code (lawd_cd or umd_cd)")
    complexes_list.add_argument("--build-year-min", type=int, help="Filter by minimum build year")
    complexes_list.add_argument("--build-year-max", type=int, help="Filter by maximum build year")
    complexes_list.add_argument("--has-coords-only", action="store_true", 
                                help="Show only complexes with coordinates")
    complexes_list.add_argument("--limit", type=int, default=100, help="Maximum number of results")
    
    # 단지 검색 명령
    complexes_search = complexes_sub.add_parser("search", help="Search complexes by name")
    complexes_search.add_argument("query", help="Search query")
    complexes_search.add_argument("--db-path", default=config["default_db_path"])
    complexes_search.add_argument("--limit", type=int, default=50, help="Maximum number of results")
    
    # 단지 상세 정보 조회 명령
    complexes_info = complexes_sub.add_parser("info", help="Get detailed information for a complex")
    complexes_info.add_argument("apt_seq", help="Complex ID (apt_seq)")
    complexes_info.add_argument("--db-path", default=config["default_db_path"])
    
    # 단지 지오코딩 명령
    complexes_geocode = complexes_sub.add_parser("geocode", help="Geocode complexes without coordinates")
    complexes_geocode.add_argument("--db-path", default=config["default_db_path"])
    complexes_geocode.add_argument("--api-key", help="Kakao Maps API key (or use KAKAO_API_KEY in .env)")
    complexes_geocode.add_argument("--api-type", choices=["kakao", "naver"], default="kakao", 
                                  help="Geocoding API provider (default: kakao)")
    complexes_geocode.add_argument("--limit", type=int, default=50, 
                                  help="Maximum number of complexes to geocode")
    complexes_geocode.add_argument("--delay", type=float, default=1.0, 
                                  help="Delay between API requests in seconds (default: 1.0)")
    
    # 단지 외부 링크 생성 명령
    complexes_links = complexes_sub.add_parser("links", help="Generate or update external links for a complex")
    complexes_links.add_argument("apt_seq", help="Complex ID (apt_seq)")
    complexes_links.add_argument("--db-path", default=config["default_db_path"])

    # 역/역세권 관리 명령 추가
    stations = subparsers.add_parser("stations", help="Manage station data and nearest-station mapping")
    stations_sub = stations.add_subparsers(dest="stations_cmd", required=True)

    stations_import = stations_sub.add_parser("import", help="Import station coordinates from CSV")
    stations_import.add_argument("--db-path", default=config["default_db_path"])
    stations_import.add_argument("--csv-path", required=True, help="Station CSV path")
    stations_import.add_argument("--overwrite", action="store_true", help="Delete existing stations before import")

    stations_rebuild = stations_sub.add_parser("rebuild", help="Rebuild nearest-station mapping for complexes")
    stations_rebuild.add_argument("--db-path", default=config["default_db_path"])
    stations_rebuild.add_argument("--region-code", help="Optional region filter (lawd_cd or umd_cd)")
    stations_rebuild.add_argument("--limit", type=int, help="Optional max number of complexes to process")
    stations_rebuild.add_argument("--max-distance-m", type=float, help="Optional max allowed nearest distance (meters)")

    stations_status = stations_sub.add_parser("status", help="Show station/nearest mapping status")
    stations_status.add_argument("--db-path", default=config["default_db_path"])

    # 학교/학군 관리 명령 추가
    schools = subparsers.add_parser("schools", help="Manage school data and nearest-school mapping")
    schools_sub = schools.add_subparsers(dest="schools_cmd", required=True)

    schools_import = schools_sub.add_parser("import", help="Import school coordinates and stats from CSV")
    schools_import.add_argument("--db-path", default=config["default_db_path"])
    schools_import.add_argument("--csv-path", required=True, help="School CSV path")
    schools_import.add_argument("--overwrite", action="store_true", help="Delete existing schools before import")

    schools_rebuild = schools_sub.add_parser("rebuild", help="Rebuild nearest-school mapping for complexes")
    schools_rebuild.add_argument("--db-path", default=config["default_db_path"])
    schools_rebuild.add_argument("--region-code", help="Optional region filter (lawd_cd or umd_cd)")
    schools_rebuild.add_argument("--limit", type=int, help="Optional max number of complexes to process")
    schools_rebuild.add_argument("--max-distance-m", type=float, help="Optional max allowed nearest distance (meters)")
    schools_rebuild.add_argument("--school-level", help="Optional school level filter (예: 초등학교/중학교/고등학교)")

    schools_status = schools_sub.add_parser("status", help="Show school/nearest mapping status")
    schools_status.add_argument("--db-path", default=config["default_db_path"])

    # ── 연립다세대 관리 ───────────────────────────────────────────────────────
    _add_nonopt_commands(subparsers, config, "villa", "연립다세대")

    # ── 단독다가구 관리 ───────────────────────────────────────────────────────
    _add_nonopt_commands(subparsers, config, "house", "단독다가구")

    return parser


def _add_nonopt_commands(subparsers, config, ptype, label):
    """villa/house 두 유형의 공통 커맨드 파서를 등록한다."""
    # {ptype}-ingest
    ingest_p = subparsers.add_parser(f"{ptype}-ingest", help=f"Ingest {label} trade data")
    ingest_p.add_argument("--lawd-cd", default=config["default_lawd_cd"])
    ingest_p.add_argument("--start-yyyymm", default=config["default_start_yyyymm"])
    ingest_p.add_argument("--end-yyyymm", default=config["default_end_yyyymm"])
    ingest_p.add_argument("--raw-xml", choices=["keep", "drop"], default=config["default_raw_xml"])
    ingest_p.add_argument("--db-path", default=config["default_db_path"])
    ingest_p.add_argument("--num-of-rows", type=int, default=config["default_num_of_rows"])
    ingest_p.add_argument("--overwrite", action="store_true")

    # {ptype}-batch-ingest
    batch_p = subparsers.add_parser(f"{ptype}-batch-ingest", help=f"Batch ingest {label} data for multiple regions")
    batch_p.add_argument("--db-path", default=config["default_db_path"])
    batch_p.add_argument("--start-yyyymm", default=config["default_start_yyyymm"])
    batch_p.add_argument("--end-yyyymm", default=config["default_end_yyyymm"])
    batch_p.add_argument("--raw-xml", choices=["keep", "drop"], default=config["default_raw_xml"])
    batch_p.add_argument("--num-of-rows", type=int, default=config["default_num_of_rows"])
    batch_p.add_argument("--regions", nargs="+")
    batch_p.add_argument("--continue-on-error", action="store_true")
    batch_p.add_argument("--overwrite", action="store_true")

    # {ptype}-aggregate
    agg_p = subparsers.add_parser(f"{ptype}-aggregate", help=f"Aggregate {label} monthly stats")
    agg_p.add_argument("--start-yyyymm", default=config["default_start_yyyymm"])
    agg_p.add_argument("--end-yyyymm", default=config["default_end_yyyymm"])
    agg_p.add_argument("--db-path", default=config["default_db_path"])

    # {ptype}-buildings
    bldg_p = subparsers.add_parser(f"{ptype}-buildings", help=f"Manage {label} building data")
    bldg_sub = bldg_p.add_subparsers(dest=f"{ptype}_buildings_cmd", required=True)

    bldg_init = bldg_sub.add_parser("init", help="Extract building master from transactions")
    bldg_init.add_argument("--db-path", default=config["default_db_path"])
    bldg_init.add_argument("--min-transactions", type=int, default=3)

    bldg_list = bldg_sub.add_parser("list", help="List buildings")
    bldg_list.add_argument("--db-path", default=config["default_db_path"])
    bldg_list.add_argument("--region-code")
    bldg_list.add_argument("--build-year-min", type=int)
    bldg_list.add_argument("--build-year-max", type=int)
    bldg_list.add_argument("--has-coords-only", action="store_true")
    bldg_list.add_argument("--limit", type=int, default=100)

    bldg_search = bldg_sub.add_parser("search", help="Search buildings by name")
    bldg_search.add_argument("query")
    bldg_search.add_argument("--db-path", default=config["default_db_path"])
    bldg_search.add_argument("--limit", type=int, default=50)

    bldg_info = bldg_sub.add_parser("info", help="Show building detail")
    bldg_info.add_argument("bldg_id")
    bldg_info.add_argument("--db-path", default=config["default_db_path"])

    bldg_geocode = bldg_sub.add_parser("geocode", help="Geocode buildings without coordinates")
    bldg_geocode.add_argument("--db-path", default=config["default_db_path"])
    bldg_geocode.add_argument("--api-key")
    bldg_geocode.add_argument("--api-type", choices=["kakao", "naver"], default="kakao")
    bldg_geocode.add_argument("--limit", type=int, default=50)
    bldg_geocode.add_argument("--delay", type=float, default=1.0)


def handle_regions_command(args):
    """지역 관리 명령을 처리합니다."""
    manager = RegionManager(args.db_path)
    
    if args.regions_cmd == "init":
        # 지역 데이터 초기화
        result = init_region_data(args.db_path, args.csv_path, overwrite=args.overwrite)
        
        if result["success"]:
            print(f"지역 데이터 초기화 완료: {result['imported_count']}개 지역 가져옴, {result['skipped_count']}개 스킵")
        else:
            print(f"지역 데이터 초기화 실패: {result['error']}")
    
    elif args.regions_cmd == "list":
        # 지역 목록 조회
        if args.active_only:
            regions = manager.get_active_regions()
            print(f"활성화된 지역 목록 ({len(regions)}개):")
        else:
            regions = manager.get_all_regions(args.type)
            print(f"전체 지역 목록 ({len(regions)}개):")
        
        # 목록 출력
        print(f"{'코드':<8} {'활성화':<6} {'유형':<10} {'이름':<30}")
        print("-" * 60)
        
        for region in regions:
            is_active = "Y" if region["is_active"] else "N"
            print(f"{region['lawd_cd']:<8} {is_active:<6} {region['region_type']:<10} {region['region_name']:<30}")
    
    elif args.regions_cmd == "search":
        # 지역 검색
        regions = manager.search_regions(args.query)
        
        if not regions:
            print(f"검색어 '{args.query}'에 해당하는 지역을 찾을 수 없습니다.")
            return
            
        print(f"'{args.query}' 검색 결과 ({len(regions)}개):")
        print(f"{'코드':<8} {'활성화':<6} {'유형':<10} {'이름':<30}")
        print("-" * 60)
        
        for region in regions:
            is_active = "Y" if region["is_active"] else "N"
            print(f"{region['lawd_cd']:<8} {is_active:<6} {region['region_type']:<10} {region['region_name']:<30}")
    
    elif args.regions_cmd == "activate":
        # 지역 활성화
        result = manager.bulk_set_active_status(args.codes, True)
        
        if result["success"]:
            print(f"{result['affected_count']}개 지역 활성화 완료")
        else:
            print(f"지역 활성화 실패: {result['error']}")
    
    elif args.regions_cmd == "deactivate":
        # 지역 비활성화
        result = manager.bulk_set_active_status(args.codes, False)
        
        if result["success"]:
            print(f"{result['affected_count']}개 지역 비활성화 완료")
        else:
            print(f"지역 비활성화 실패: {result['error']}")
    
    elif args.regions_cmd == "status":
        # 지역 현황 조회
        status_data = manager.get_data_status()
        
        if args.active_only:
            status_data = [item for item in status_data if item["is_active"]]
        
        print(f"지역별 데이터 수집 현황 ({len(status_data)}개):")
        print(f"{'코드':<8} {'지역명':<25} {'활성화':<6} {'수집월':<6} {'최초월':<8} {'최근월':<8} {'성공':<6} {'일부':<6} {'실패':<6} {'거래수':<8}")
        print("-" * 90)
        
        for item in status_data:
            is_active = "Y" if item["is_active"] else "N"
            collected = item["collected_months"] or 0
            oldest = item["oldest_month"] or "-"
            latest = item["latest_month"] or "-"
            success = item["success_count"] or 0
            partial = item["partial_count"] or 0
            failed = item["failed_count"] or 0
            tx_count = item["total_transactions"] or 0
            
            print(f"{item['lawd_cd']:<8} {item['region_name'][:23]:<25} {is_active:<6} {collected:<6} "
                  f"{oldest:<8} {latest:<8} {success:<6} {partial:<6} {failed:<6} {tx_count:<8,}")


def handle_complexes_command(args):
    """단지 관리 명령을 처리합니다."""
    import json  # Import here to avoid unbound errors
    manager = ComplexManager(args.db_path)
    
    if args.complexes_cmd == "init":
        # 단지 정보 초기화
        result = init_complexes(args.db_path, args.min_transactions)
        
        if result["total"] > 0:
            print(f"단지 정보 초기화 완료:")
            print(f"- 총 단지 수: {result['total']}개")
            print(f"- 신규 추가: {result['inserted']}개")
            print(f"- 업데이트: {result['updated']}개")
            print(f"- 실패: {result['failed']}개")
        else:
            print("초기화할 단지 정보가 없습니다. 트랜잭션 데이터를 먼저 수집하세요.")
    
    elif args.complexes_cmd == "list":
        # 단지 목록 조회
        complexes = manager.get_all_complexes(
            region_code=args.region_code,
            build_year_min=args.build_year_min,
            build_year_max=args.build_year_max,
            has_coords_only=args.has_coords_only,
            limit=args.limit
        )
        
        print(f"단지 목록 ({len(complexes)}개):")
        print(f"{'단지 ID':<15} {'단지명':<30} {'건축년도':<10} {'지역코드':<10} {'좌표유무':<10}")
        print("-" * 80)
        
        for complex in complexes:
            has_coords = "O" if complex.get("latitude") and complex.get("longitude") else "X"
            print(f"{complex['apt_seq']:<15} {complex['name'][:28]:<30} "
                  f"{complex.get('build_year', ''):<10} {complex.get('lawd_cd', ''):<10} {has_coords:<10}")
    
    elif args.complexes_cmd == "search":
        # 단지 검색
        complexes = manager.search_complexes(args.query, args.limit)
        
        if not complexes:
            print(f"검색어 '{args.query}'에 해당하는 단지를 찾을 수 없습니다.")
            return
            
        print(f"'{args.query}' 검색 결과 ({len(complexes)}개):")
        print(f"{'단지 ID':<15} {'단지명':<30} {'건축년도':<10} {'지역코드':<10} {'좌표유무':<10}")
        print("-" * 80)
        
        for complex in complexes:
            has_coords = "O" if complex.get("latitude") and complex.get("longitude") else "X"
            print(f"{complex['apt_seq']:<15} {complex['name'][:28]:<30} "
                  f"{complex.get('build_year', ''):<10} {complex.get('lawd_cd', ''):<10} {has_coords:<10}")
    
    elif args.complexes_cmd == "info":
        # 단지 상세 정보 조회
        complex_data = manager.get_complex(args.apt_seq)
        
        if not complex_data:
            print(f"단지 ID '{args.apt_seq}'를 찾을 수 없습니다.")
            return
            
        print(f"단지 정보: {complex_data['name']} ({args.apt_seq})")
        print("-" * 50)
        print(f"지번 주소: {complex_data.get('address', '정보 없음')}")
        print(f"도로명 주소: {complex_data.get('road_address', '정보 없음')}")
        print(f"건축년도: {complex_data.get('build_year', '정보 없음')}")
        print(f"지역코드: {complex_data.get('lawd_cd', '정보 없음')}")
        
        # 좌표 정보 출력
        if complex_data.get('latitude') and complex_data.get('longitude'):
            print(f"좌표: 위도 {complex_data['latitude']}, 경도 {complex_data['longitude']}")
        else:
            print("좌표: 정보 없음")
            
        # 거래 통계 출력
        if complex_data.get('tx_count'):
            print("\n거래 통계:")
            print(f"총 거래 건수: {complex_data['tx_count']}건")
            print(f"최저가: {complex_data.get('min_price', '정보 없음'):,}만원")
            print(f"최고가: {complex_data.get('max_price', '정보 없음'):,}만원")
            print(f"평균가: {complex_data.get('avg_price', '정보 없음'):,.1f}만원")
            print(f"최초 거래: {complex_data.get('oldest_tx', '정보 없음')}")
            print(f"최근 거래: {complex_data.get('latest_tx', '정보 없음')}")
            
        # 외부 링크 정보 출력
        if complex_data.get('external_links'):
            links = json.loads(complex_data['external_links'])
            
            print("\n외부 링크:")
            for site, url in links.items():
                print(f"- {site}: {url}")
    
    elif args.complexes_cmd == "geocode":
        # API 키 결정
        from dotenv import load_dotenv
        load_dotenv()
        
        api_key = args.api_key or os.getenv("KAKAO_API_KEY")
        if not api_key:
            print("오류: Kakao Maps API 키가 제공되지 않았습니다.")
            print("--api-key 옵션을 사용하거나 .env 파일에 KAKAO_API_KEY를 설정하세요.")
            return
        
        # 단지 지오코딩
        missing_count = manager.get_missing_coordinates_count()
        if missing_count == 0:
            print("모든 단지에 좌표가 설정되어 있습니다.")
            return
        
        print(f"좌표가 없는 단지: {missing_count}개")
        print(f"처리할 단지 수: {min(args.limit, missing_count)}개")
        print(f"사용할 API: {args.api_type} (요청 간격: {args.delay}초)")
        
        # 사용자 확인
        confirm = input("지오코딩을 시작하시겠습니까? (y/n): ").strip().lower()
        if confirm != 'y':
            print("지오코딩이 취소되었습니다.")
            return
        
        # 지오코딩 실행
        result = batch_geocode_complexes(
            db_path=args.db_path,
            api_key=api_key,
            api_type=args.api_type,
            limit=args.limit,
            delay=args.delay
        )
        
        print("\n지오코딩 완료:")
        print(f"- 총 처리: {result['total']}개")
        print(f"- 성공: {result['success']}개")
        print(f"- 실패: {result['failed']}개")
        print(f"- 건너뜀: {result['skipped']}개")
    
    elif args.complexes_cmd == "links":
        # 단지 외부 링크 생성/업데이트
        complex_data = manager.get_complex(args.apt_seq)
        
        if not complex_data:
            print(f"단지 ID '{args.apt_seq}'를 찾을 수 없습니다.")
            return
        
        # 현재 있는 링크 불러오기
        links_dict = {}
        if complex_data.get('external_links'):
            try:
                links_dict = json.loads(complex_data['external_links'])
                print(f"기존 외부 링크:")
                for site, url in links_dict.items():
                    print(f"- {site}: {url}")
            except:
                pass
        
        # 새 링크 생성
        apt_nm = complex_data['name']
        region_name = None
        
        # 트랜잭션에서 읍면동 정보 찾기
        conn = connect(args.db_path)
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT umd_nm FROM transactions 
            WHERE apt_seq = ? AND umd_nm IS NOT NULL 
            LIMIT 1
            """,
            (args.apt_seq,)
        )
        row = cursor.fetchone()
        if row:
            region_name = row[0]
        conn.close()
        
        if not region_name:
            print(f"경고: 지역명 정보를 찾을 수 없어 정확한 링크를 생성할 수 없습니다.")
            region_name = ""
        
        # 링크 생성 및 업데이트
        links_dict = manager._generate_property_links(apt_nm, region_name)
        result = manager.update_complex_external_links(args.apt_seq, json.loads(links_dict))
        
        if result["success"]:
            print("\n외부 링크 업데이트 완료:")
            for site, url in json.loads(links_dict).items():
                print(f"- {site}: {url}")
        else:
            print(f"외부 링크 업데이트 실패: {result.get('error', '알 수 없는 오류')}")


def handle_buildings_command(args, property_type: str):
    """villa-buildings / house-buildings 명령을 처리한다."""
    cmd_attr = f"{property_type}_buildings_cmd"
    cmd = getattr(args, cmd_attr)
    manager = BuildingManager(args.db_path, property_type)
    label = "연립다세대" if property_type == "villa" else "단독다가구"

    if cmd == "init":
        result = init_buildings(args.db_path, property_type, args.min_transactions)
        if result.get("error"):
            print(f"초기화 실패: {result['error']}")
        else:
            print(f"{label} 건물 정보 초기화 완료: 총 {result['total']}개 "
                  f"(신규 {result['inserted']} / 업데이트 {result['updated']} / 실패 {result['failed']})")

    elif cmd == "list":
        buildings = manager.get_all(
            region_code=args.region_code,
            build_year_min=args.build_year_min,
            build_year_max=args.build_year_max,
            has_coords_only=args.has_coords_only,
            limit=args.limit,
        )
        print(f"{label} 건물 목록 ({len(buildings)}개):")
        print(f"{'건물 ID':<35} {'건물명':<25} {'건축년도':<10} {'지역코드':<10} {'좌표':<6}")
        print("-" * 90)
        for b in buildings:
            coords = "O" if b.get("latitude") and b.get("longitude") else "X"
            print(f"{b['bldg_id']:<35} {(b['name'] or '')[:23]:<25} "
                  f"{b.get('build_year', ''):<10} {b.get('lawd_cd', ''):<10} {coords:<6}")

    elif cmd == "search":
        buildings = manager.search(args.query, args.limit)
        if not buildings:
            print(f"'{args.query}'에 해당하는 건물이 없습니다.")
            return
        print(f"'{args.query}' 검색 결과 ({len(buildings)}개):")
        for b in buildings:
            print(f"  {b['bldg_id']}  {b['name']}  (건축년도: {b.get('build_year', '-')})")

    elif cmd == "info":
        data = manager.get(args.bldg_id)
        if not data:
            print(f"건물 ID '{args.bldg_id}'를 찾을 수 없습니다.")
            return
        print(f"{label} 건물 정보: {data['name']} ({args.bldg_id})")
        print(f"  주소:      {data.get('address', '-')}")
        print(f"  도로명:    {data.get('road_address', '-')}")
        print(f"  건축년도:  {data.get('build_year', '-')}")
        print(f"  지역코드:  {data.get('lawd_cd', '-')}")
        if data.get("latitude"):
            print(f"  좌표:      {data['latitude']}, {data['longitude']}")
        if data.get("tx_count"):
            print(f"  거래건수:  {data['tx_count']}건  (최초 {data.get('oldest_tx','-')} ~ 최근 {data.get('latest_tx','-')})")

    elif cmd == "geocode":
        from dotenv import load_dotenv
        load_dotenv()
        api_key = args.api_key or os.getenv("KAKAO_API_KEY")
        if not api_key:
            print("오류: API 키가 없습니다. --api-key 또는 .env의 KAKAO_API_KEY를 설정하세요.")
            return
        missing = manager.count_without_coordinates()
        if missing == 0:
            print("모든 건물에 좌표가 있습니다.")
            return
        print(f"좌표 없는 건물: {missing}개 / 처리할 건물: {min(args.limit, missing)}개")
        confirm = input("지오코딩을 시작하시겠습니까? (y/n): ").strip().lower()
        if confirm != "y":
            print("취소되었습니다.")
            return
        buildings = manager.get_without_coordinates(limit=args.limit)
        success_cnt = failed_cnt = 0
        import time as _time
        from .geocoding import geocode_address
        for b in buildings:
            query_str = b.get("address") or b.get("name", "")
            if not query_str:
                failed_cnt += 1
                continue
            try:
                coords = geocode_address(query_str, api_key, args.api_type)
                if coords:
                    manager.update_coordinates(b["bldg_id"], coords["lat"], coords["lng"])
                    success_cnt += 1
                else:
                    failed_cnt += 1
            except Exception:
                failed_cnt += 1
            _time.sleep(args.delay)
        print(f"지오코딩 완료: 성공 {success_cnt} / 실패 {failed_cnt}")


def _batch_ingest_nonopt(db_path, start_yyyymm, end_yyyymm, raw_xml, num_of_rows,
                         regions, continue_on_error, api_key, base_url, overwrite,
                         ingest_range_fn, label):
    """villa/house 다중 지역 일괄 수집 공통 로직."""
    months = list(month_range(start_yyyymm, end_yyyymm))
    print(f"[{label}] 처리할 월 범위: {start_yyyymm} ~ {end_yyyymm} (총 {len(months)}개월)")

    manager = RegionManager(db_path)
    if regions:
        region_list = [r for code in regions for r in [manager.get_region(code)] if r]
    else:
        region_list = manager.get_active_regions()

    if not region_list:
        print("처리할 지역이 없습니다.")
        return

    conn = connect(db_path)
    init_schema(conn)

    for i, region in enumerate(region_list, 1):
        lawd_cd = region["lawd_cd"]
        rname = region["region_name"]
        print(f"[{i}/{len(region_list)}] {rname} ({lawd_cd}) 수집 중...")
        try:
            ingest_range_fn(
                conn=conn, api_key=api_key, base_url=base_url,
                lawd_cd=lawd_cd, start_yyyymm=start_yyyymm, end_yyyymm=end_yyyymm,
                num_of_rows=num_of_rows, raw_xml=raw_xml, overwrite=overwrite,
            )
            print(f"  완료")
        except Exception as e:
            print(f"  오류: {e}")
            if not continue_on_error:
                break

    print(f"[{label}] 일괄 수집 완료")


def batch_ingest_regions(db_path, start_yyyymm, end_yyyymm, raw_xml, num_of_rows,
                         regions, continue_on_error, api_key, base_url, overwrite=False):
    """여러 지역의 데이터를 일괄 수집합니다."""
    # 월 범위 계산
    months = list(month_range(start_yyyymm, end_yyyymm))
    print(f"처리할 월 범위: {start_yyyymm} ~ {end_yyyymm} (총 {len(months)}개월)")
    
    # 처리할 지역 결정
    manager = RegionManager(db_path)
    
    if regions:
        # 사용자가 지정한 지역 코드 사용
        region_list = []
        for code in regions:
            region = manager.get_region(code)
            if region:
                region_list.append(region)
            else:
                print(f"경고: 지역 코드 '{code}'를 찾을 수 없습니다. 건너뜁니다.")
    else:
        # 활성화된 지역 사용
        region_list = manager.get_active_regions()
    
    if not region_list:
        print("처리할 지역이 없습니다. regions 명령으로 활성화할 지역을 설정하세요.")
        return
    
    print(f"처리할 지역 ({len(region_list)}개):")
    for region in region_list:
        print(f"- {region['region_name']} ({region['lawd_cd']})")
    
    # 연결 및 스키마 초기화
    conn = connect(db_path)
    init_schema(conn)
    
    # 지역별 데이터 수집
    for i, region in enumerate(region_list, 1):
        lawd_cd = region['lawd_cd']
        region_name = region['region_name']
        
        print(f"\n[{i}/{len(region_list)}] {region_name} ({lawd_cd}) 데이터 수집 중...")
        
        try:
            # 데이터 수집 실행
            ingest_range(
                conn=conn,
                api_key=api_key,
                base_url=base_url,
                lawd_cd=lawd_cd,
                start_yyyymm=start_yyyymm,
                end_yyyymm=end_yyyymm,
                num_of_rows=num_of_rows,
                raw_xml=raw_xml,
                overwrite=overwrite,
            )
            print(f"{region_name} ({lawd_cd}) 데이터 수집 완료")
        
        except Exception as e:
            error_msg = f"{region_name} ({lawd_cd}) 데이터 수집 중 오류 발생: {str(e)}"
            print(error_msg)
            
            if continue_on_error:
                print("계속 진행합니다.")
            else:
                print("오류로 인해 중단합니다.")
                break
    
    print("\n일괄 데이터 수집 완료")


def handle_stations_command(args):
    if args.stations_cmd == "import":
        result = import_stations_csv(args.db_path, args.csv_path, overwrite=args.overwrite)
        if result.get("success"):
            print(
                "역 데이터 가져오기 완료: "
                f"inserted={result['inserted']} updated={result['updated']} skipped={result['skipped']}"
            )
        else:
            print(f"역 데이터 가져오기 실패: {result.get('error', 'unknown error')}")
        return


def handle_schools_command(args):
    if args.schools_cmd == "import":
        result = import_schools_csv(args.db_path, args.csv_path, overwrite=args.overwrite)
        if result.get("success"):
            print(
                "학교 데이터 가져오기 완료: "
                f"inserted={result['inserted']} updated={result['updated']} skipped={result['skipped']}"
            )
        else:
            print(f"학교 데이터 가져오기 실패: {result.get('error', 'unknown error')}")
        return

    if args.schools_cmd == "rebuild":
        result = rebuild_complex_nearest_school(
            args.db_path,
            region_code=args.region_code,
            limit=args.limit,
            max_distance_m=args.max_distance_m,
            school_level=args.school_level,
        )
        if result.get("success"):
            print(
                "최근접 학교 매핑 재계산 완료: "
                f"processed={result['processed']} upserted={result['upserted']} "
                f"skipped_far={result['skipped_far']} schools={result['schools']}"
            )
        else:
            print(f"최근접 학교 매핑 재계산 실패: {result.get('error', 'unknown error')}")
        return

    if args.schools_cmd == "status":
        status = get_school_status(args.db_path)
        if not status.get("success"):
            print(f"상태 조회 실패: {status.get('error', 'unknown error')}")
            return
        print(
            "학교 데이터 상태: "
            f"schools={status['schools']} mapped_complexes={status['mapped_complexes']} "
            f"complexes_with_coords={status['complexes_with_coords']}"
        )
        return

    if args.stations_cmd == "rebuild":
        result = rebuild_complex_nearest_station(
            args.db_path,
            region_code=args.region_code,
            limit=args.limit,
            max_distance_m=args.max_distance_m,
        )
        if result.get("success"):
            print(
                "최근접 역 매핑 재계산 완료: "
                f"processed={result['processed']} upserted={result['upserted']} "
                f"skipped_far={result['skipped_far']} stations={result['stations']}"
            )
        else:
            print(f"최근접 역 매핑 재계산 실패: {result.get('error', 'unknown error')}")
        return

    if args.stations_cmd == "status":
        status = get_station_status(args.db_path)
        if not status.get("success"):
            print(f"상태 조회 실패: {status.get('error', 'unknown error')}")
            return
        print(
            "역세권 데이터 상태: "
            f"stations={status['stations']} mapped_complexes={status['mapped_complexes']} "
            f"complexes_with_coords={status['complexes_with_coords']}"
        )
        return


def main():
    # 한글 콘솔 출력을 위한 인코딩 설정
    encoding_info = setup_console_encoding()
    
    config = load_config()
    parser = build_parser(config)
    args = parser.parse_args()
    
    # 디버깅용 인코딩 정보 출력 (--debug 옵션이 있을 경우)
    if hasattr(args, 'debug') and args.debug:
        print(f"시스템: {encoding_info['system']}")
        print(f"로케일: {encoding_info['locale']}")
        print(f"인코딩: {encoding_info['encoding']}")
        print(f"표준 출력 인코딩: {sys.stdout.encoding}")
        print(f"표준 오류 인코딩: {sys.stderr.encoding}")
    
    _NO_DIRECT_CONN = {
        "regions", "batch-ingest", "complexes", "stations", "schools",
        "villa-batch-ingest", "villa-buildings",
        "house-batch-ingest", "house-buildings",
    }
    os.makedirs(os.path.dirname(args.db_path), exist_ok=True)
    if args.command not in _NO_DIRECT_CONN:
        conn = connect(args.db_path)
        init_schema(conn)
    else:
        conn = None

    if args.command == "ingest":
        ingest_range(
            conn=conn,
            api_key=config["api_key"],
            base_url=config["base_url"],
            lawd_cd=args.lawd_cd,
            start_yyyymm=args.start_yyyymm,
            end_yyyymm=args.end_yyyymm,
            num_of_rows=args.num_of_rows,
            raw_xml=args.raw_xml,
            overwrite=args.overwrite,
        )
    elif args.command == "aggregate":
        from .stats import aggregate_range
        aggregate_range(args.db_path, args.start_yyyymm, args.end_yyyymm)
    elif args.command == "undervalued":
        print_undervalued_report(
            db_path=args.db_path,
            area_bucket=args.area_bucket,
            region_type=args.region_type,
            region_code=args.region_code,
            age_min=args.age_min,
            age_max=args.age_max,
            percentile=args.percentile,
            months=args.months,
            min_transactions=args.min_transactions
        )
    elif args.command == "report":
        generate_monthly_report(
            db_path=args.db_path,
            yyyymm=args.yyyymm,
            region_code=args.region_code,
            area_bucket=args.area_bucket,
            top_n=args.top_n,
            export_path=args.export
        )
    elif args.command == "outliers":
        detect_outliers(
            db_path=args.db_path,
            yyyymm=args.yyyymm,
            region_code=args.region_code,
            z_score_threshold=args.z_score,
            export_path=args.export
        )
    elif args.command == "trend":
        visualize_price_trend(
            db_path=args.db_path,
            region_code=args.region_code,
            area_bucket=args.area_bucket,
            start_yyyymm=args.start_yyyymm,
            end_yyyymm=args.end_yyyymm,
            export_path=args.export
        )
    elif args.command == "compare":
        visualize_complex_comparison(
            db_path=args.db_path,
            complex_ids=args.complex_ids,
            yyyymm=args.yyyymm,
            export_path=args.export
        )
    elif args.command == "regions":
        handle_regions_command(args)
    elif args.command == "complexes":
        handle_complexes_command(args)
    elif args.command == "batch-ingest":
        batch_ingest_regions(
            db_path=args.db_path,
            start_yyyymm=args.start_yyyymm,
            end_yyyymm=args.end_yyyymm,
            raw_xml=args.raw_xml,
            num_of_rows=args.num_of_rows,
            regions=args.regions,
            continue_on_error=args.continue_on_error,
            api_key=config["api_key"],
            base_url=config["base_url"],
            overwrite=args.overwrite,
        )
    elif args.command == "stations":
        handle_stations_command(args)
    elif args.command == "schools":
        handle_schools_command(args)

    # ── 연립다세대 ──────────────────────────────────────────────────────────
    elif args.command == "villa-ingest":
        ingest_villa_range(
            conn=conn,
            api_key=config["api_key"],
            base_url=config["villa_base_url"],
            lawd_cd=args.lawd_cd,
            start_yyyymm=args.start_yyyymm,
            end_yyyymm=args.end_yyyymm,
            num_of_rows=args.num_of_rows,
            raw_xml=args.raw_xml,
            overwrite=args.overwrite,
        )
    elif args.command == "villa-batch-ingest":
        _batch_ingest_nonopt(
            db_path=args.db_path,
            start_yyyymm=args.start_yyyymm,
            end_yyyymm=args.end_yyyymm,
            raw_xml=args.raw_xml,
            num_of_rows=args.num_of_rows,
            regions=args.regions,
            continue_on_error=args.continue_on_error,
            api_key=config["api_key"],
            base_url=config["villa_base_url"],
            overwrite=args.overwrite,
            ingest_range_fn=ingest_villa_range,
            label="연립다세대",
        )
    elif args.command == "villa-aggregate":
        from .stats import aggregate_villa_range
        aggregate_villa_range(args.db_path, args.start_yyyymm, args.end_yyyymm)
    elif args.command == "villa-buildings":
        handle_buildings_command(args, "villa")

    # ── 단독다가구 ──────────────────────────────────────────────────────────
    elif args.command == "house-ingest":
        ingest_house_range(
            conn=conn,
            api_key=config["api_key"],
            base_url=config["house_base_url"],
            lawd_cd=args.lawd_cd,
            start_yyyymm=args.start_yyyymm,
            end_yyyymm=args.end_yyyymm,
            num_of_rows=args.num_of_rows,
            raw_xml=args.raw_xml,
            overwrite=args.overwrite,
        )
    elif args.command == "house-batch-ingest":
        _batch_ingest_nonopt(
            db_path=args.db_path,
            start_yyyymm=args.start_yyyymm,
            end_yyyymm=args.end_yyyymm,
            raw_xml=args.raw_xml,
            num_of_rows=args.num_of_rows,
            regions=args.regions,
            continue_on_error=args.continue_on_error,
            api_key=config["api_key"],
            base_url=config["house_base_url"],
            overwrite=args.overwrite,
            ingest_range_fn=ingest_house_range,
            label="단독다가구",
        )
    elif args.command == "house-aggregate":
        from .stats import aggregate_house_range
        aggregate_house_range(args.db_path, args.start_yyyymm, args.end_yyyymm)
    elif args.command == "house-buildings":
        handle_buildings_command(args, "house")


if __name__ == "__main__":
    main()
