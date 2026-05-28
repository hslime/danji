# -*- coding: utf-8 -*-
import csv
import io
import json
import math
import os
import re
import sqlite3
import time
import urllib.parse
import urllib.request
from urllib.error import HTTPError
from pathlib import Path
from typing import Any

import requests

from .db import connect, init_schema


DEFAULT_SCHOOL_SOURCE_URL = (
    "https://www.data.go.kr/cmm/cmm/fileDownload.do?"
    "atchFileId=FILE_000000003227159&fileDetailSn=1&insertDataPrcus=N"
)

DEFAULT_SCHOOL_ODCLOUD_API_URL = (
    "https://api.odcloud.kr/api/15039731/v1/uddi:1fcb72a0-ba75-4c97-a045-9ef7e3ef43c0"
)

DEFAULT_SCHOOL_DATA_GO_IDS = (
    "15039731",  # 인천 연수구 관내 학교 현황
    "15060792",  # 인천 미추홀구 관내 학교 현황
)

DEFAULT_SCHOOL_DATA_GO_IDS_METRO = (
    "15039731",  # 인천 연수구 관내 학교 현황
    "15060792",  # 인천 미추홀구 관내 학교 현황
    "15064805",  # 경기 구리시 학교현황
    "15130789",  # 경기도 부동산포털 학교정보 (data.gg)
)

DEFAULT_SCHOOL_DATA_GO_IDS_METRO_SEOUL = (
    "15039731",  # 인천 연수구 관내 학교 현황
    "15060792",  # 인천 미추홀구 관내 학교 현황
    "15064805",  # 경기 구리시 학교현황
    "15130789",  # 경기도 부동산포털 학교정보 (data.gg)
    "15113000",  # 서울 동부교육지원청 관내 학교 정보
    "15053612",  # 서울 남부교육지원청 관내학교정보
    "15053494",  # 서울 강동송파교육지원청 관내 학교 정보
    "3071208",  # 서울 성북강북교육지원청 관내 학교 목록
    "15053922",  # 서울 성동광진교육지원청 관내 초등학교 정보
    "15053607",  # 서울 강서양천교육지원청 초중학교 현황
)


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _pick(row: dict[str, str], keys: list[str]) -> str:
    for key in keys:
        value = (row.get(key) or "").strip()
        if value:
            return value
    return ""


def _to_int(value: str) -> int | None:
    token = value.strip()
    if not token:
        return None
    cleaned = token.replace(",", "")
    try:
        return int(float(cleaned))
    except ValueError:
        return None


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return r * c


def normalize_school_level(raw_school_level: str | None) -> str:
    level = (raw_school_level or "").strip()
    if not level:
        return ""

    normalized = level.lower().replace(" ", "")
    if "초" in level or "elementary" in normalized:
        return "초등학교"
    if "중" in level or "middle" in normalized:
        return "중학교"
    if "고" in level or "high" in normalized:
        return "고등학교"
    if "유" in level or "kindergarten" in normalized:
        return "유치원"
    if "특수" in level:
        return "특수학교"
    return level


def _derive_school_level(raw_school_level: str | None, school_name: str | None = None) -> str:
    direct = normalize_school_level(raw_school_level)
    if direct:
        return direct
    return normalize_school_level(school_name)


def _sum_numeric_values(values: list[int | None]) -> int | None:
    numbers = [value for value in values if value is not None]
    if not numbers:
        return None
    return sum(numbers)


def _sum_matching_fields(row: dict[str, str], suffix: str, excludes: tuple[str, ...] = ()) -> int | None:
    values: list[int | None] = []
    for key, value in row.items():
        compact = key.replace(" ", "")
        if not compact.endswith(suffix):
            continue
        if any(exclude in compact for exclude in excludes):
            continue
        values.append(_to_int(value))
    return _sum_numeric_values(values)


def _decode_csv_bytes(raw_bytes: bytes) -> str:
    for encoding in ("utf-8-sig", "cp949", "euc-kr"):
        try:
            return raw_bytes.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw_bytes.decode("utf-8", errors="replace")


def resolve_data_go_file_download_url(data_go_id: str, timeout_sec: float = 30.0) -> str:
    dataset_id = data_go_id.strip()
    if not dataset_id:
        raise ValueError("data.go.kr 데이터셋 ID가 비어 있습니다.")

    page_url = f"https://www.data.go.kr/data/{dataset_id}/fileData.do"
    request = urllib.request.Request(page_url, headers={"User-Agent": "apt-school-sync/1.0"})
    with urllib.request.urlopen(request, timeout=timeout_sec) as response:
        html_text = response.read().decode("utf-8", errors="replace")

    match = re.search(r'"contentUrl"\s*:\s*"([^"]+)"', html_text)
    if not match:
        raise RuntimeError(f"data.go.kr({dataset_id})에서 contentUrl을 찾을 수 없습니다.")

    content_url = match.group(1).replace("\\/", "/")
    if content_url.startswith("/"):
        return f"https://www.data.go.kr{content_url}"
    return content_url


def _build_internal_school_rows_from_csv_text(
    csv_text: str,
    require_coordinates: bool = True,
) -> dict[str, Any]:
    rows: list[dict[str, str]] = []
    seen_school_ids: set[str] = set()
    read_count = 0
    skipped_count = 0

    reader = csv.DictReader(io.StringIO(csv_text))
    for raw in reader:
        read_count += 1
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}

        school_name = _pick(row, ["school_name", "name", "학교명", "기관명"])
        school_level = _derive_school_level(
            _pick(row, ["school_level", "level", "학교급", "학제구분", "구분", "학교구분"]),
            school_name,
        )
        school_id = _pick(row, ["school_id", "id", "school_code", "표준학교코드", "학교코드"])
        address = _pick(row, ["address", "도로명주소", "소재지", "주소", "주 소", "학교주소"])

        lat_raw = _pick(row, ["latitude", "lat", "y", "위도"])
        lon_raw = _pick(row, ["longitude", "lon", "lng", "x", "경도"])
        if not school_name:
            skipped_count += 1
            continue

        latitude_text = ""
        longitude_text = ""
        if lat_raw and lon_raw:
            try:
                latitude_text = str(float(lat_raw))
                longitude_text = str(float(lon_raw))
            except ValueError:
                if require_coordinates:
                    skipped_count += 1
                    continue
        elif require_coordinates:
            skipped_count += 1
            continue

        student_count = _to_int(_pick(row, ["student_count", "students", "학생수", "학생(원아)수"]))
        if student_count is None:
            student_count = _sum_numeric_values([
                _to_int(_pick(row, ["남학생수"])),
                _to_int(_pick(row, ["여학생수"])),
            ])
        if student_count is None:
            student_count = _sum_matching_fields(row, "학생수", excludes=("교사당", "졸업"))

        class_count = _to_int(_pick(row, ["class_count", "classes", "학급수"]))
        if class_count is None:
            class_count = _sum_matching_fields(row, "학급수")

        if not school_id:
            school_id = f"{school_name}|{school_level or 'UNK'}|{address or 'NOADDR'}"
        if school_id in seen_school_ids:
            skipped_count += 1
            continue
        seen_school_ids.add(school_id)

        rows.append(
            {
                "school_id": school_id,
                "school_name": school_name,
                "school_level": school_level,
                "student_count": "" if student_count is None else str(student_count),
                "class_count": "" if class_count is None else str(class_count),
                "address": address,
                "latitude": latitude_text,
                "longitude": longitude_text,
            }
        )

    return {
        "rows": rows,
        "read_count": read_count,
        "skipped_count": skipped_count,
    }


def _download_csv_text(url: str, timeout_sec: float) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.netloc == "data.gg.go.kr" and parsed.path.endswith("/portal/data/service/selectServicePage.do"):
        query_params = urllib.parse.parse_qs(parsed.query)
        inf_id = (query_params.get("infId") or [""])[0].strip()
        inf_seq = (query_params.get("infSeq") or ["1"])[0].strip() or "1"
        if not inf_id:
            raise RuntimeError(f"data.gg source URL에서 infId를 찾을 수 없습니다: {url}")

        session = requests.Session()
        session.get(url, timeout=timeout_sec)
        download_url = f"{parsed.scheme}://{parsed.netloc}/portal/data/sheet/downloadSheetData.do"
        response = session.post(
            download_url,
            data={
                "rows": "100",
                "infId": inf_id,
                "infSeq": inf_seq,
                "downloadType": "C",
                "loc": "",
            },
            headers={
                "Referer": url,
                "Origin": f"{parsed.scheme}://{parsed.netloc}",
                "User-Agent": "apt-school-sync/1.0",
            },
            timeout=timeout_sec,
        )
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "")
        if "text/csv" not in content_type and "application/octet-stream" not in content_type:
            raise RuntimeError(f"data.gg CSV 다운로드 실패: content-type={content_type}")
        return _decode_csv_bytes(response.content)

    request = urllib.request.Request(url, headers={"User-Agent": "apt-school-sync/1.0"})
    with urllib.request.urlopen(request, timeout=timeout_sec) as response:
        raw_bytes = response.read()
    return _decode_csv_bytes(raw_bytes)


def _fetch_odcloud_rows(
    api_url: str,
    timeout_sec: float,
    service_key: str | None,
    page_size: int,
    max_pages: int,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    page = 1
    while page <= max_pages:
        params: dict[str, str | int] = {
            "page": page,
            "perPage": page_size,
            "returnType": "JSON",
        }
        if service_key:
            params["serviceKey"] = service_key

        query = urllib.parse.urlencode(params)
        request_url = f"{api_url}?{query}"
        request = urllib.request.Request(request_url, headers={"User-Agent": "apt-school-sync/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=timeout_sec) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            if exc.code == 401:
                raise RuntimeError(
                    "ODCloud API 인증에 실패했습니다. "
                    "--api-service-key 또는 DATA_GO_KR_API_KEY를 확인하세요."
                ) from exc
            raise

        data = payload.get("data") or []
        if not data:
            break

        rows.extend(data)
        total_count = int(payload.get("totalCount") or 0)
        if total_count and len(rows) >= total_count:
            break
        page += 1

    return rows


def _build_internal_school_rows_from_source_url(
    source_url: str,
    timeout_sec: float,
    api_service_key: str | None,
    page_size: int,
    max_pages: int,
    require_coordinates: bool = True,
) -> dict[str, Any]:
    using_odcloud = "api.odcloud.kr/api/" in source_url

    if using_odcloud:
        resolved_key = api_service_key or os.getenv("DATA_GO_KR_API_KEY") or os.getenv("PUBLIC_DATA_API_KEY")
        odcloud_rows = _fetch_odcloud_rows(
            api_url=source_url,
            timeout_sec=timeout_sec,
            service_key=resolved_key,
            page_size=page_size,
            max_pages=max_pages,
        )
        csv_buffer = io.StringIO()
        fieldnames = sorted({k for row in odcloud_rows for k in row.keys()})
        writer = csv.DictWriter(csv_buffer, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(odcloud_rows)
        csv_text = csv_buffer.getvalue()
    else:
        csv_text = _download_csv_text(source_url, timeout_sec=timeout_sec)

    built = _build_internal_school_rows_from_csv_text(
        csv_text,
        require_coordinates=require_coordinates,
    )
    built["source_url"] = source_url
    return built


def _merge_school_rows(row_groups: list[list[dict[str, str]]]) -> dict[str, Any]:
    merged_by_id: dict[str, dict[str, str]] = {}
    duplicate_count = 0

    for rows in row_groups:
        for row in rows:
            school_id = (row.get("school_id") or "").strip()
            if not school_id:
                continue
            if school_id in merged_by_id:
                duplicate_count += 1
                continue
            merged_by_id[school_id] = row

    merged_rows = [merged_by_id[k] for k in sorted(merged_by_id.keys())]
    return {
        "rows": merged_rows,
        "duplicate_count": duplicate_count,
    }


def _write_internal_school_csv(output_csv_path: str, rows: list[dict[str, str]]) -> str:
    out_path = Path(output_csv_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "school_id",
                "school_name",
                "school_level",
                "student_count",
                "class_count",
                "address",
                "latitude",
                "longitude",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)
    return str(out_path)


def geocode_school_rows(
    rows: list[dict[str, str]],
    api_key: str,
    api_type: str = "kakao",
    delay_sec: float = 0.0,
    max_attempts: int | None = None,
) -> dict[str, Any]:
    if not api_key.strip():
        raise RuntimeError("학교 좌표 보완 지오코딩에는 API 키가 필요합니다.")

    from .geocoding import GeocodingService

    geocoder = GeocodingService(api_key=api_key, api_type=api_type)

    out_rows: list[dict[str, str]] = []
    attempted = 0
    geocoded = 0
    failed = 0
    skipped_existing = 0
    skipped_no_address = 0
    skipped_limit = 0

    for row in rows:
        current = dict(row)
        lat_raw = (current.get("latitude") or "").strip()
        lon_raw = (current.get("longitude") or "").strip()
        if lat_raw and lon_raw:
            skipped_existing += 1
            out_rows.append(current)
            continue

        if max_attempts is not None and attempted >= max_attempts:
            skipped_limit += 1
            out_rows.append(current)
            continue

        address = (current.get("address") or "").strip()
        if not address:
            skipped_no_address += 1
            out_rows.append(current)
            continue

        attempted += 1
        school_name = (current.get("school_name") or "").strip()
        compact_address = re.sub(r"\s+", " ", address.replace(",", " ")).strip()
        plain_address = re.sub(r"\([^\)]*\)", "", compact_address).strip()

        candidates: list[str] = []
        for query in [
            address,
            compact_address,
            plain_address,
            f"{school_name} {compact_address}".strip(),
            school_name,
        ]:
            token = query.strip()
            if token and token not in candidates:
                candidates.append(token)

        success = False
        for query in candidates:
            result = geocoder.geocode_address(query)
            if not result.get("success"):
                continue
            current["latitude"] = str(result["latitude"])
            current["longitude"] = str(result["longitude"])
            geocoded += 1
            success = True
            break

        if not success and api_type == "kakao" and school_name:
            keyword_result = _geocode_kakao_keyword(school_name=school_name, api_key=api_key)
            if keyword_result.get("success"):
                current["latitude"] = str(keyword_result["latitude"])
                current["longitude"] = str(keyword_result["longitude"])
                geocoded += 1
                success = True

        if not success:
            failed += 1

        out_rows.append(current)
        if delay_sec > 0:
            time.sleep(delay_sec)

    return {
        "rows": out_rows,
        "attempted": attempted,
        "geocoded": geocoded,
        "failed": failed,
        "skipped_existing": skipped_existing,
        "skipped_no_address": skipped_no_address,
        "skipped_limit": skipped_limit,
    }


def _geocode_kakao_keyword(school_name: str, api_key: str, timeout_sec: float = 10.0) -> dict[str, Any]:
    keyword = school_name.strip()
    if not keyword:
        return {"success": False, "error": "학교명이 비어 있습니다."}
    if not api_key.strip():
        return {"success": False, "error": "Kakao API 키가 없습니다."}

    try:
        response = requests.get(
            "https://dapi.kakao.com/v2/local/search/keyword.json",
            params={"query": keyword},
            headers={"Authorization": f"KakaoAK {api_key}"},
            timeout=timeout_sec,
        )
        response.raise_for_status()
        payload = response.json()
    except Exception as exc:
        return {"success": False, "error": str(exc)}

    documents = payload.get("documents") or []
    if not documents:
        return {"success": False, "error": "키워드 결과가 없습니다."}

    normalized_keyword = re.sub(r"\s+", "", keyword)

    def _score(doc: dict[str, Any]) -> int:
        place_name = re.sub(r"\s+", "", str(doc.get("place_name") or ""))
        category = str(doc.get("category_name") or "")
        score = 0
        if place_name == normalized_keyword:
            score += 4
        if normalized_keyword in place_name or place_name in normalized_keyword:
            score += 2
        if "학교" in category:
            score += 1
        return score

    ranked = sorted(documents, key=_score, reverse=True)
    top = ranked[0]
    try:
        latitude = float(top["y"])
        longitude = float(top["x"])
    except Exception:
        return {"success": False, "error": "키워드 결과에 좌표가 없습니다."}

    return {
        "success": True,
        "latitude": latitude,
        "longitude": longitude,
        "source": "kakao-keyword",
        "matched_place_name": str(top.get("place_name") or ""),
    }


def sync_public_school_csv(
    output_csv_path: str,
    source_url: str = DEFAULT_SCHOOL_SOURCE_URL,
    timeout_sec: float = 30.0,
    api_service_key: str | None = None,
    page_size: int = 1000,
    max_pages: int = 100,
    geocode_missing: bool = False,
    geocode_api_key: str | None = None,
    geocode_api_type: str = "kakao",
    geocode_delay_sec: float = 0.0,
    geocode_max_attempts: int | None = None,
) -> dict[str, Any]:
    built = _build_internal_school_rows_from_source_url(
        source_url=source_url,
        timeout_sec=timeout_sec,
        api_service_key=api_service_key,
        page_size=page_size,
        max_pages=max_pages,
        require_coordinates=not geocode_missing,
    )

    rows = built["rows"]
    geocode_result: dict[str, Any] | None = None
    if geocode_missing:
        key = (geocode_api_key or os.getenv("KAKAO_API_KEY") or "").strip()
        geocode_result = geocode_school_rows(
            rows=rows,
            api_key=key,
            api_type=geocode_api_type,
            delay_sec=geocode_delay_sec,
            max_attempts=geocode_max_attempts,
        )
        rows = geocode_result["rows"]

    output_path = _write_internal_school_csv(output_csv_path, rows)

    result = {
        "success": True,
        "source_url": source_url,
        "output_csv_path": output_path,
        "read_count": int(built["read_count"]),
        "written_count": len(rows),
        "skipped_count": int(built["skipped_count"]),
    }
    if geocode_result is not None:
        result.update(
            {
                "geocode_attempted": int(geocode_result["attempted"]),
                "geocode_success": int(geocode_result["geocoded"]),
                "geocode_failed": int(geocode_result["failed"]),
                "geocode_skipped_existing": int(geocode_result["skipped_existing"]),
                "geocode_skipped_no_address": int(geocode_result["skipped_no_address"]),
                "geocode_skipped_limit": int(geocode_result["skipped_limit"]),
            }
        )
    return result


def sync_public_school_csv_multi(
    output_csv_path: str,
    source_urls: list[str] | None = None,
    data_go_ids: list[str] | None = None,
    timeout_sec: float = 30.0,
    api_service_key: str | None = None,
    page_size: int = 1000,
    max_pages: int = 100,
    geocode_missing: bool = False,
    geocode_api_key: str | None = None,
    geocode_api_type: str = "kakao",
    geocode_delay_sec: float = 0.0,
    geocode_max_attempts: int | None = None,
) -> dict[str, Any]:
    resolved_source_urls: list[str] = []
    seen_sources: set[str] = set()

    def _append_source(url: str) -> None:
        token = url.strip()
        if not token or token in seen_sources:
            return
        seen_sources.add(token)
        resolved_source_urls.append(token)

    for src in source_urls or []:
        _append_source(src)

    for data_id in data_go_ids or []:
        _append_source(resolve_data_go_file_download_url(data_id, timeout_sec=timeout_sec))

    if not resolved_source_urls:
        _append_source(DEFAULT_SCHOOL_SOURCE_URL)

    per_source: list[dict[str, Any]] = []
    groups: list[list[dict[str, str]]] = []
    total_read = 0
    total_skipped = 0

    for source_url in resolved_source_urls:
        built = _build_internal_school_rows_from_source_url(
            source_url=source_url,
            timeout_sec=timeout_sec,
            api_service_key=api_service_key,
            page_size=page_size,
            max_pages=max_pages,
            require_coordinates=not geocode_missing,
        )
        groups.append(built["rows"])
        total_read += int(built["read_count"])
        total_skipped += int(built["skipped_count"])
        per_source.append(
            {
                "source_url": source_url,
                "read_count": int(built["read_count"]),
                "written_count": len(built["rows"]),
                "skipped_count": int(built["skipped_count"]),
            }
        )

    merged = _merge_school_rows(groups)
    merged_rows = merged["rows"]

    geocode_result: dict[str, Any] | None = None
    if geocode_missing:
        key = (geocode_api_key or os.getenv("KAKAO_API_KEY") or "").strip()
        geocode_result = geocode_school_rows(
            rows=merged_rows,
            api_key=key,
            api_type=geocode_api_type,
            delay_sec=geocode_delay_sec,
            max_attempts=geocode_max_attempts,
        )
        merged_rows = geocode_result["rows"]

    output_path = _write_internal_school_csv(output_csv_path, merged_rows)

    result = {
        "success": True,
        "output_csv_path": output_path,
        "read_count": total_read,
        "written_count": len(merged_rows),
        "skipped_count": total_skipped,
        "duplicate_count": int(merged["duplicate_count"]),
        "sources": per_source,
    }
    if geocode_result is not None:
        result.update(
            {
                "geocode_attempted": int(geocode_result["attempted"]),
                "geocode_success": int(geocode_result["geocoded"]),
                "geocode_failed": int(geocode_result["failed"]),
                "geocode_skipped_existing": int(geocode_result["skipped_existing"]),
                "geocode_skipped_no_address": int(geocode_result["skipped_no_address"]),
                "geocode_skipped_limit": int(geocode_result["skipped_limit"]),
            }
        )
    return result


def import_schools_csv(db_path: str, csv_path: str, overwrite: bool = False) -> dict[str, Any]:
    path = Path(csv_path)
    if not path.exists() or not path.is_file():
        return {"success": False, "error": f"CSV 파일을 찾을 수 없습니다: {csv_path}"}

    base_conn = connect(db_path)
    try:
        init_schema(base_conn)
    finally:
        base_conn.close()

    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        if overwrite:
            cur.execute("DELETE FROM schools")

        inserted = 0
        updated = 0
        skipped = 0

        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                school_name = _pick(row, ["school_name", "name", "학교명"])
                school_level = _derive_school_level(
                    _pick(row, ["school_level", "level", "학교급", "학제구분", "구분"]),
                    school_name,
                )
                school_id = _pick(row, ["school_id", "id", "school_code", "표준학교코드", "학교코드"])
                address = _pick(row, ["address", "도로명주소", "소재지", "주소", "주 소"])

                lat_raw = _pick(row, ["latitude", "lat", "y", "위도"])
                lon_raw = _pick(row, ["longitude", "lon", "lng", "x", "경도"])

                if not school_name or not lat_raw or not lon_raw:
                    skipped += 1
                    continue

                try:
                    latitude = float(lat_raw)
                    longitude = float(lon_raw)
                except ValueError:
                    skipped += 1
                    continue

                student_count = _to_int(_pick(row, ["student_count", "students", "학생수", "학생(원아)수"]))
                class_count = _to_int(_pick(row, ["class_count", "classes", "학급수"]))

                if not school_id:
                    school_id = f"{school_name}|{school_level or 'UNK'}|{address or 'NOADDR'}"

                cur.execute("SELECT 1 FROM schools WHERE school_id = ?", (school_id,))
                exists = cur.fetchone() is not None

                cur.execute(
                    """
                    INSERT INTO schools (
                        school_id,
                        school_name,
                        school_level,
                        student_count,
                        class_count,
                        address,
                        latitude,
                        longitude,
                        source,
                        updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(school_id) DO UPDATE SET
                        school_name = excluded.school_name,
                        school_level = excluded.school_level,
                        student_count = excluded.student_count,
                        class_count = excluded.class_count,
                        address = excluded.address,
                        latitude = excluded.latitude,
                        longitude = excluded.longitude,
                        source = excluded.source,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (
                        school_id,
                        school_name,
                        school_level or None,
                        student_count,
                        class_count,
                        address or None,
                        latitude,
                        longitude,
                        "csv",
                    ),
                )

                if exists:
                    updated += 1
                else:
                    inserted += 1

        conn.commit()
        return {
            "success": True,
            "inserted": inserted,
            "updated": updated,
            "skipped": skipped,
            "total": inserted + updated,
        }
    except Exception as exc:
        conn.rollback()
        return {"success": False, "error": str(exc)}
    finally:
        conn.close()


def rebuild_complex_nearest_school(
    db_path: str,
    region_code: str | None = None,
    limit: int | None = None,
    max_distance_m: float | None = None,
    school_level: str | None = None,
) -> dict[str, Any]:
    base_conn = connect(db_path)
    try:
        init_schema(base_conn)
    finally:
        base_conn.close()

    conn = _connect(db_path)
    try:
        cur = conn.cursor()

        school_where = ["latitude IS NOT NULL", "longitude IS NOT NULL"]
        school_params: list[Any] = []
        if school_level:
            school_where.append("school_level = ?")
            school_params.append(normalize_school_level(school_level))

        schools = cur.execute(
            f"""
            SELECT school_id, school_name, school_level, student_count, class_count, latitude, longitude
            FROM schools
            WHERE {' AND '.join(school_where)}
            """,
            school_params,
        ).fetchall()
        if not schools:
            return {"success": False, "error": "schools 데이터가 없습니다. 먼저 schools import를 실행하세요."}

        where = ["latitude IS NOT NULL", "longitude IS NOT NULL"]
        params: list[Any] = []
        if region_code:
            if len(region_code) <= 5:
                where.append("lawd_cd = ?")
            else:
                where.append("umd_cd = ?")
            params.append(region_code)

        query = f"SELECT apt_seq, latitude, longitude FROM complexes WHERE {' AND '.join(where)} ORDER BY apt_seq"
        if limit is not None and limit > 0:
            query += " LIMIT ?"
            params.append(limit)

        complexes = cur.execute(query, params).fetchall()
        processed = 0
        upserted = 0
        skipped_far = 0

        for comp in complexes:
            processed += 1
            best_school = None
            best_distance = None

            clat = float(comp["latitude"])
            clon = float(comp["longitude"])
            for sch in schools:
                dist = _haversine_m(clat, clon, float(sch["latitude"]), float(sch["longitude"]))
                if best_distance is None or dist < best_distance:
                    best_distance = dist
                    best_school = sch

            if best_school is None or best_distance is None:
                continue

            if max_distance_m is not None and best_distance > max_distance_m:
                skipped_far += 1
                continue

            cur.execute(
                """
                INSERT INTO complex_nearest_school (
                    apt_seq,
                    school_id,
                    school_name,
                    school_level,
                    student_count,
                    class_count,
                    distance_m,
                    school_latitude,
                    school_longitude,
                    computed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(apt_seq) DO UPDATE SET
                    school_id = excluded.school_id,
                    school_name = excluded.school_name,
                    school_level = excluded.school_level,
                    student_count = excluded.student_count,
                    class_count = excluded.class_count,
                    distance_m = excluded.distance_m,
                    school_latitude = excluded.school_latitude,
                    school_longitude = excluded.school_longitude,
                    computed_at = CURRENT_TIMESTAMP
                """,
                (
                    comp["apt_seq"],
                    best_school["school_id"],
                    best_school["school_name"],
                    best_school["school_level"],
                    best_school["student_count"],
                    best_school["class_count"],
                    float(best_distance),
                    float(best_school["latitude"]),
                    float(best_school["longitude"]),
                ),
            )
            upserted += 1

        conn.commit()
        return {
            "success": True,
            "processed": processed,
            "upserted": upserted,
            "skipped_far": skipped_far,
            "schools": len(schools),
        }
    except Exception as exc:
        conn.rollback()
        return {"success": False, "error": str(exc)}
    finally:
        conn.close()


def get_school_status(db_path: str) -> dict[str, Any]:
    base_conn = connect(db_path)
    try:
        init_schema(base_conn)
    finally:
        base_conn.close()

    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        schools = cur.execute("SELECT COUNT(*) AS cnt FROM schools").fetchone()["cnt"]
        mapped = cur.execute("SELECT COUNT(*) AS cnt FROM complex_nearest_school").fetchone()["cnt"]
        with_coords = cur.execute(
            "SELECT COUNT(*) AS cnt FROM complexes WHERE latitude IS NOT NULL AND longitude IS NOT NULL"
        ).fetchone()["cnt"]
        return {
            "success": True,
            "schools": int(schools),
            "mapped_complexes": int(mapped),
            "complexes_with_coords": int(with_coords),
        }
    finally:
        conn.close()
