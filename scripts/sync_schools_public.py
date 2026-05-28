#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""공공 학교 원천을 내부 schools CSV 포맷으로 동기화한다."""

from __future__ import annotations

import argparse
import importlib
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

schools_mod = importlib.import_module("src.schools")
DEFAULT_SCHOOL_DATA_GO_IDS = schools_mod.DEFAULT_SCHOOL_DATA_GO_IDS
DEFAULT_SCHOOL_DATA_GO_IDS_METRO = schools_mod.DEFAULT_SCHOOL_DATA_GO_IDS_METRO
DEFAULT_SCHOOL_DATA_GO_IDS_METRO_SEOUL = schools_mod.DEFAULT_SCHOOL_DATA_GO_IDS_METRO_SEOUL
DEFAULT_SCHOOL_SOURCE_URL = schools_mod.DEFAULT_SCHOOL_SOURCE_URL
DEFAULT_SCHOOL_ODCLOUD_API_URL = schools_mod.DEFAULT_SCHOOL_ODCLOUD_API_URL
sync_public_school_csv_multi = schools_mod.sync_public_school_csv_multi


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="학교 원천 데이터 CSV 동기화")
    parser.add_argument(
        "--source-url",
        action="append",
        default=[],
        help="원천 URL (여러 개 지정 가능)",
    )
    parser.add_argument(
        "--data-go-id",
        action="append",
        default=[],
        help="data.go.kr 파일데이터 ID (예: 15039731, 여러 개 지정 가능)",
    )
    parser.add_argument(
        "--profile",
        choices=["none", "incheon-core", "metro-starter", "metro-seoul"],
        default="metro-starter",
        help="미리 정의된 data.go.kr 소스 묶음 (기본: metro-starter)",
    )
    parser.add_argument(
        "--output",
        default="data/schools_public.csv",
        help="출력 CSV 경로 (기본: data/schools_public.csv)",
    )
    parser.add_argument(
        "--timeout-sec",
        type=float,
        default=30.0,
        help="다운로드/호출 타임아웃(초)",
    )
    parser.add_argument(
        "--api-service-key",
        help="ODCloud API 서비스키 (미지정 시 DATA_GO_KR_API_KEY 또는 PUBLIC_DATA_API_KEY 환경변수 사용)",
    )
    parser.add_argument(
        "--odcloud",
        action="store_true",
        help=f"ODCloud API 사용 ({DEFAULT_SCHOOL_ODCLOUD_API_URL})",
    )
    parser.add_argument(
        "--page-size",
        type=int,
        default=1000,
        help="ODCloud API 페이지 크기",
    )
    parser.add_argument(
        "--max-pages",
        type=int,
        default=100,
        help="ODCloud API 최대 페이지 수",
    )
    parser.add_argument(
        "--geocode-missing",
        action="store_true",
        help="위경도가 없는 학교를 주소 기반 지오코딩으로 보완",
    )
    parser.add_argument(
        "--geocode-api-key",
        help="지오코딩 API 키 (기본: KAKAO_API_KEY 환경변수)",
    )
    parser.add_argument(
        "--geocode-api-type",
        choices=["kakao", "naver"],
        default="kakao",
        help="지오코딩 API 타입",
    )
    parser.add_argument(
        "--geocode-delay-sec",
        type=float,
        default=0.2,
        help="지오코딩 요청 간 지연(초)",
    )
    parser.add_argument(
        "--geocode-limit",
        type=int,
        help="지오코딩 최대 시도 건수",
    )
    return parser.parse_args()


def main() -> None:
    load_dotenv()
    args = parse_args()

    source_urls = list(args.source_url)
    data_go_ids = list(args.data_go_id)

    if args.profile == "incheon-core":
        data_go_ids.extend(DEFAULT_SCHOOL_DATA_GO_IDS)
    elif args.profile == "metro-starter":
        data_go_ids.extend(DEFAULT_SCHOOL_DATA_GO_IDS_METRO)
    elif args.profile == "metro-seoul":
        data_go_ids.extend(DEFAULT_SCHOOL_DATA_GO_IDS_METRO_SEOUL)
    if args.odcloud:
        source_urls.append(DEFAULT_SCHOOL_ODCLOUD_API_URL)
    if not source_urls and not data_go_ids:
        source_urls.append(DEFAULT_SCHOOL_SOURCE_URL)

    service_key = args.api_service_key or os.getenv("DATA_GO_KR_API_KEY") or os.getenv("PUBLIC_DATA_API_KEY")

    result = sync_public_school_csv_multi(
        output_csv_path=args.output,
        source_urls=source_urls,
        data_go_ids=data_go_ids,
        timeout_sec=args.timeout_sec,
        api_service_key=service_key,
        page_size=args.page_size,
        max_pages=args.max_pages,
        geocode_missing=args.geocode_missing,
        geocode_api_key=args.geocode_api_key or os.getenv("KAKAO_API_KEY"),
        geocode_api_type=args.geocode_api_type,
        geocode_delay_sec=args.geocode_delay_sec,
        geocode_max_attempts=args.geocode_limit,
    )

    print(
        "학교 CSV 동기화 완료: "
        f"read={result['read_count']} written={result['written_count']} "
        f"skipped={result['skipped_count']} duplicates={result['duplicate_count']} "
        f"sources={len(result['sources'])} output={result['output_csv_path']}"
    )
    if args.geocode_missing:
        print(
            "학교 지오코딩 결과: "
            f"attempted={result.get('geocode_attempted', 0)} "
            f"success={result.get('geocode_success', 0)} failed={result.get('geocode_failed', 0)} "
            f"skipped_existing={result.get('geocode_skipped_existing', 0)} "
            f"skipped_no_address={result.get('geocode_skipped_no_address', 0)} "
            f"skipped_limit={result.get('geocode_skipped_limit', 0)}"
        )


if __name__ == "__main__":
    main()
