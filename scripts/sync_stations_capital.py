#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""수도권 역 좌표 원천 CSV를 내부 포맷으로 동기화한다."""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

stations_mod = importlib.import_module("src.stations")
DEFAULT_CAPITAL_STATION_SOURCE_URL = stations_mod.DEFAULT_CAPITAL_STATION_SOURCE_URL
sync_capital_station_csv = stations_mod.sync_capital_station_csv


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="수도권 역 좌표 CSV 동기화")
    parser.add_argument(
        "--source-url",
        default=DEFAULT_CAPITAL_STATION_SOURCE_URL,
        help="원천 CSV URL",
    )
    parser.add_argument(
        "--output",
        default="data/stations_capital.csv",
        help="출력 CSV 경로 (기본: data/stations_capital.csv)",
    )
    parser.add_argument(
        "--timeout-sec",
        type=float,
        default=30.0,
        help="원천 다운로드 타임아웃(초)",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = sync_capital_station_csv(
        output_csv_path=args.output,
        source_url=args.source_url,
        timeout_sec=args.timeout_sec,
    )
    print(
        "역 CSV 동기화 완료: "
        f"read={result['read_count']} written={result['written_count']} "
        f"skipped={result['skipped_count']} output={result['output_csv_path']}"
    )


if __name__ == "__main__":
    main()
