# -*- coding: utf-8 -*-
import csv
import io
import math
import re
import sqlite3
import urllib.request
from pathlib import Path
from typing import Any

from .db import connect, init_schema


DEFAULT_CAPITAL_STATION_SOURCE_URL = (
    "https://raw.githubusercontent.com/chanyou/open-seoul-subway/master/station_code.csv"
)


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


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


def _pick(row: dict[str, str], keys: list[str]) -> str:
    for key in keys:
        value = (row.get(key) or "").strip()
        if value:
            return value
    return ""


def _extract_numeric_prefix(value: str) -> int | None:
    match = re.match(r"^(\d+)", value)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def normalize_line_name(raw_line_name: str | None) -> str:
    line_name = (raw_line_name or "").strip()
    if not line_name:
        return ""

    upper = line_name.upper()

    if "호선" in line_name or line_name.endswith("선"):
        return line_name

    if upper.startswith("A"):
        return "공항철도"
    if upper.startswith("D"):
        return "신분당선"
    if upper.startswith("U"):
        return "의정부경전철"
    if upper.startswith("Y"):
        return "용인경전철"
    if upper.startswith("S"):
        return "신림선"
    if upper.startswith("I1"):
        return "인천1호선"
    if upper.startswith("I2"):
        return "인천2호선"
    if upper.startswith("P") or upper.startswith("K"):
        return "수도권전철"

    numeric = _extract_numeric_prefix(upper)
    if numeric is None:
        return line_name

    if 100 <= numeric <= 199:
        return "1호선"
    if 200 <= numeric <= 299:
        return "2호선"
    if 300 <= numeric <= 399:
        return "3호선"
    if 409 <= numeric <= 499:
        return "4호선"
    if 510 <= numeric <= 599:
        return "5호선"
    if 610 <= numeric <= 648:
        return "6호선"
    if 690 <= numeric <= 699:
        return "김포골드라인"
    if numeric in {701, 702}:
        return "서해선"
    if 709 <= numeric <= 799:
        return "7호선"
    if 810 <= numeric <= 826:
        return "8호선"
    if 841 <= numeric <= 850:
        return "서해선"
    if 901 <= numeric <= 938:
        return "9호선"
    if 941 <= numeric <= 953:
        return "우이신설선"

    return line_name


def _build_internal_station_rows_from_open_seoul_csv(csv_text: str) -> dict[str, Any]:
    rows: list[dict[str, str]] = []
    seen_station_ids: set[str] = set()
    read_count = 0
    skipped_count = 0

    reader = csv.DictReader(io.StringIO(csv_text))
    for raw in reader:
        read_count += 1
        row = {(k or "").strip(): (v or "").strip() for k, v in raw.items()}

        station_id = _pick(row, ["station_code", "external_code", "seoulmetro_code"])
        station_name = _pick(row, ["station_name(kor)", "station_name", "역명"])
        line_code = _pick(row, ["external_code", "seoulmetro_code"])
        line_name = normalize_line_name(line_code)

        latitude = _pick(row, ["lat", "latitude", "위도"])
        longitude = _pick(row, ["lng", "longitude", "경도"])

        if not station_id or not station_name or not latitude or not longitude:
            skipped_count += 1
            continue
        if station_id in seen_station_ids:
            skipped_count += 1
            continue

        seen_station_ids.add(station_id)
        rows.append(
            {
                "station_id": station_id,
                "station_name": station_name,
                "line_name": line_name,
                "latitude": latitude,
                "longitude": longitude,
            }
        )

    return {
        "rows": rows,
        "read_count": read_count,
        "skipped_count": skipped_count,
    }


def sync_capital_station_csv(
    output_csv_path: str,
    source_url: str = DEFAULT_CAPITAL_STATION_SOURCE_URL,
    timeout_sec: float = 30.0,
) -> dict[str, Any]:
    with urllib.request.urlopen(source_url, timeout=timeout_sec) as response:
        csv_text = response.read().decode("utf-8-sig")

    built = _build_internal_station_rows_from_open_seoul_csv(csv_text)
    rows = built["rows"]

    out_path = Path(output_csv_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["station_id", "station_name", "line_name", "latitude", "longitude"],
        )
        writer.writeheader()
        writer.writerows(rows)

    return {
        "success": True,
        "source_url": source_url,
        "output_csv_path": str(out_path),
        "read_count": int(built["read_count"]),
        "written_count": len(rows),
        "skipped_count": int(built["skipped_count"]),
    }


def import_stations_csv(db_path: str, csv_path: str, overwrite: bool = False) -> dict[str, Any]:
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
            cur.execute("DELETE FROM stations")

        inserted = 0
        updated = 0
        skipped = 0

        with path.open("r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            for row in reader:
                station_name = _pick(row, ["station_name", "name", "역명", "station"])
                line_name = normalize_line_name(_pick(row, ["line_name", "line", "노선", "line_nm"]))
                station_id = _pick(row, ["station_id", "id", "code", "역코드"])

                lat_raw = _pick(row, ["latitude", "lat", "y", "위도"])
                lon_raw = _pick(row, ["longitude", "lon", "lng", "x", "경도"])

                if not station_name or not lat_raw or not lon_raw:
                    skipped += 1
                    continue

                try:
                    latitude = float(lat_raw)
                    longitude = float(lon_raw)
                except ValueError:
                    skipped += 1
                    continue

                if not station_id:
                    station_id = f"{station_name}|{line_name or 'N/A'}"

                cur.execute(
                    "SELECT 1 FROM stations WHERE station_id = ?",
                    (station_id,),
                )
                exists = cur.fetchone() is not None

                cur.execute(
                    """
                    INSERT INTO stations (
                        station_id, station_name, line_name, latitude, longitude, source, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(station_id) DO UPDATE SET
                        station_name = excluded.station_name,
                        line_name = excluded.line_name,
                        latitude = excluded.latitude,
                        longitude = excluded.longitude,
                        source = excluded.source,
                        updated_at = CURRENT_TIMESTAMP
                    """,
                    (station_id, station_name, line_name or None, latitude, longitude, "csv"),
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


def rebuild_complex_nearest_station(
    db_path: str,
    region_code: str | None = None,
    limit: int | None = None,
    max_distance_m: float | None = None,
) -> dict[str, Any]:
    base_conn = connect(db_path)
    try:
        init_schema(base_conn)
    finally:
        base_conn.close()

    conn = _connect(db_path)
    try:
        cur = conn.cursor()

        station_rows = cur.execute(
            """
            SELECT station_id, station_name, line_name, latitude, longitude
            FROM stations
            """
        ).fetchall()
        if not station_rows:
            return {"success": False, "error": "stations 데이터가 없습니다. 먼저 stations import를 실행하세요."}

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
            best_station = None
            best_distance = None

            clat = float(comp["latitude"])
            clon = float(comp["longitude"])
            for st in station_rows:
                dist = _haversine_m(clat, clon, float(st["latitude"]), float(st["longitude"]))
                if best_distance is None or dist < best_distance:
                    best_distance = dist
                    best_station = st

            if best_station is None or best_distance is None:
                continue

            if max_distance_m is not None and best_distance > max_distance_m:
                skipped_far += 1
                continue

            cur.execute(
                """
                INSERT INTO complex_nearest_station (
                    apt_seq,
                    station_id,
                    station_name,
                    line_name,
                    distance_m,
                    station_latitude,
                    station_longitude,
                    computed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(apt_seq) DO UPDATE SET
                    station_id = excluded.station_id,
                    station_name = excluded.station_name,
                    line_name = excluded.line_name,
                    distance_m = excluded.distance_m,
                    station_latitude = excluded.station_latitude,
                    station_longitude = excluded.station_longitude,
                    computed_at = CURRENT_TIMESTAMP
                """,
                (
                    comp["apt_seq"],
                    best_station["station_id"],
                    best_station["station_name"],
                    best_station["line_name"],
                    float(best_distance),
                    float(best_station["latitude"]),
                    float(best_station["longitude"]),
                ),
            )
            upserted += 1

        conn.commit()
        return {
            "success": True,
            "processed": processed,
            "upserted": upserted,
            "skipped_far": skipped_far,
            "stations": len(station_rows),
        }
    except Exception as exc:
        conn.rollback()
        return {"success": False, "error": str(exc)}
    finally:
        conn.close()


def get_station_status(db_path: str) -> dict[str, Any]:
    base_conn = connect(db_path)
    try:
        init_schema(base_conn)
    finally:
        base_conn.close()

    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        stations = cur.execute("SELECT COUNT(*) AS cnt FROM stations").fetchone()["cnt"]
        mapped = cur.execute("SELECT COUNT(*) AS cnt FROM complex_nearest_station").fetchone()["cnt"]
        with_coords = cur.execute(
            "SELECT COUNT(*) AS cnt FROM complexes WHERE latitude IS NOT NULL AND longitude IS NOT NULL"
        ).fetchone()["cnt"]
        return {
            "success": True,
            "stations": int(stations),
            "mapped_complexes": int(mapped),
            "complexes_with_coords": int(with_coords),
        }
    finally:
        conn.close()
