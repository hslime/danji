# -*- coding: utf-8 -*-
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from ..undervalued import find_undervalued_complexes
from ..utils import get_area_bucket_label


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
TEXT_EXTENSIONS = {".txt", ".md", ".json", ".csv", ".log"}
AREA_BUCKET_OPTIONS = ["LT59", "B59", "B84", "B102", "GT"]


def _station_distance_bonus(distance_m: float | None) -> float:
    if distance_m is None:
        return 0.0
    if distance_m <= 300:
        return 30.0
    if distance_m <= 500:
        return 24.0
    if distance_m <= 700:
        return 18.0
    if distance_m <= 1000:
        return 12.0
    if distance_m <= 1500:
        return 6.0
    return 0.0


def _school_distance_bonus(distance_m: float | None) -> float:
    if distance_m is None:
        return 0.0
    if distance_m <= 100:
        return 6.0
    if distance_m <= 150:
        return 4.0
    if distance_m <= 250:
        return 2.0
    if distance_m <= 400:
        return 1.0
    return 0.0


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    cur = conn.cursor()
    cur.execute(
        "SELECT COUNT(*) AS cnt FROM sqlite_master WHERE type='table' AND name = ?",
        (table_name,),
    )
    row = cur.fetchone()
    return bool(row and row["cnt"] > 0)


def get_area_bucket_options() -> list[dict[str, str]]:
    return [{"value": bucket, "label": get_area_bucket_label(bucket)} for bucket in AREA_BUCKET_OPTIONS]


def has_complexes_data(db_path: str) -> bool:
    conn = _connect(db_path)
    try:
        if not _table_exists(conn, "complexes"):
            return False
        cur = conn.cursor()
        cur.execute("SELECT 1 AS ok FROM complexes LIMIT 1")
        return cur.fetchone() is not None
    finally:
        conn.close()


def list_region_options(db_path: str, limit: int = 200) -> list[dict[str, Any]]:
    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        if _table_exists(conn, "complexes"):
            cur.execute(
                """
                SELECT
                    c.lawd_cd,
                    COALESCE(r.region_name, c.lawd_cd) AS region_name,
                    COUNT(*) AS complex_count
                FROM complexes c
                LEFT JOIN regions r ON r.lawd_cd = c.lawd_cd
                WHERE c.lawd_cd IS NOT NULL
                GROUP BY c.lawd_cd, r.region_name
                ORDER BY complex_count DESC, c.lawd_cd
                LIMIT ?
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]

        if _table_exists(conn, "regions"):
            cur.execute(
                """
                SELECT lawd_cd, region_name, 0 AS complex_count
                FROM regions
                WHERE region_type = 'DISTRICT'
                ORDER BY is_active DESC, lawd_cd
                LIMIT ?
                """,
                (limit,),
            )
            return [dict(row) for row in cur.fetchall()]

        return []
    finally:
        conn.close()


def search_apartments(
    db_path: str,
    *,
    q: str | None = None,
    region_code: str | None = None,
    build_year_min: int | None = None,
    build_year_max: int | None = None,
    min_tx_count: int = 0,
    min_avg_deal_amount: int | None = None,
    max_avg_deal_amount: int | None = None,
    min_price_per_py: int | None = None,
    max_price_per_py: int | None = None,
    area_bucket: str | None = None,
    has_coords_only: bool = False,
    min_lat: float | None = None,
    max_lat: float | None = None,
    min_lng: float | None = None,
    max_lng: float | None = None,
    sort_by: str = "name",
    sort_order: str = "asc",
    limit: int = 20,
    offset: int = 0,
) -> dict[str, Any]:
    conn = _connect(db_path)
    try:
        if not _table_exists(conn, "complexes"):
            return {
                "items": [],
                "total": 0,
                "limit": limit,
                "offset": offset,
                "not_ready": True,
            }

        area_filter_sql = ""
        cte_params: list[object] = []
        if area_bucket:
            area_filter_sql = "WHERE cms.area_bucket = ?"
            cte_params.append(area_bucket)

        where_clauses = ["1=1"]
        where_params: list[object] = []

        if q:
            where_clauses.append("c.name LIKE ?")
            where_params.append(f"%{q.strip()}%")

        if region_code:
            region_code = region_code.strip()
            if region_code:
                if len(region_code) <= 5:
                    where_clauses.append("c.lawd_cd = ?")
                else:
                    where_clauses.append("c.umd_cd = ?")
                where_params.append(region_code)

        if build_year_min is not None:
            where_clauses.append("COALESCE(c.build_year, 0) >= ?")
            where_params.append(build_year_min)

        if build_year_max is not None:
            where_clauses.append("COALESCE(c.build_year, 9999) <= ?")
            where_params.append(build_year_max)

        if has_coords_only:
            where_clauses.append("c.latitude IS NOT NULL AND c.longitude IS NOT NULL")

        if None not in (min_lat, max_lat, min_lng, max_lng):
            assert min_lat is not None and max_lat is not None
            assert min_lng is not None and max_lng is not None
            south = min(min_lat, max_lat)
            north = max(min_lat, max_lat)
            west = min(min_lng, max_lng)
            east = max(min_lng, max_lng)
            where_clauses.append("c.latitude BETWEEN ? AND ?")
            where_params.extend([south, north])
            where_clauses.append("c.longitude BETWEEN ? AND ?")
            where_params.extend([west, east])

        if min_tx_count > 0:
            where_clauses.append("COALESCE(ts.tx_count, 0) >= ?")
            where_params.append(min_tx_count)

        if min_avg_deal_amount is not None:
            where_clauses.append("COALESCE(ts.avg_deal_amount, 0) >= ?")
            where_params.append(min_avg_deal_amount)

        if max_avg_deal_amount is not None:
            where_clauses.append("COALESCE(ts.avg_deal_amount, 0) <= ?")
            where_params.append(max_avg_deal_amount)

        if min_price_per_py is not None:
            where_clauses.append("COALESCE(ls.price_per_py, 0) >= ?")
            where_params.append(min_price_per_py)

        if max_price_per_py is not None:
            where_clauses.append("COALESCE(ls.price_per_py, 0) <= ?")
            where_params.append(max_price_per_py)

        where_sql = " AND ".join(where_clauses)
        has_nearest_table = _table_exists(conn, "complex_nearest_station")
        has_nearest_school_table = _table_exists(conn, "complex_nearest_school")

        nearest_select_sql = (
            """
            cns.station_name AS nearest_station_name,
            cns.line_name AS nearest_station_line,
            cns.distance_m AS nearest_station_dist_m
            """
            if has_nearest_table
            else """
            NULL AS nearest_station_name,
            NULL AS nearest_station_line,
            NULL AS nearest_station_dist_m
            """
        )
        nearest_join_sql = "LEFT JOIN complex_nearest_station cns ON cns.apt_seq = c.apt_seq" if has_nearest_table else ""
        nearest_school_select_sql = (
            """
            cnsch.school_name AS nearest_school_name,
            cnsch.school_level AS nearest_school_level,
            cnsch.student_count AS nearest_school_student_count,
            cnsch.distance_m AS nearest_school_dist_m
            """
            if has_nearest_school_table
            else """
            NULL AS nearest_school_name,
            NULL AS nearest_school_level,
            NULL AS nearest_school_student_count,
            NULL AS nearest_school_dist_m
            """
        )
        nearest_school_join_sql = (
            "LEFT JOIN complex_nearest_school cnsch ON cnsch.apt_seq = c.apt_seq"
            if has_nearest_school_table
            else ""
        )

        sort_columns = {
            "name": "c.name",
            "build_year": "c.build_year",
            "tx_count": "COALESCE(ts.tx_count, 0)",
            "avg_deal_amount": "COALESCE(ts.avg_deal_amount, 0)",
            "latest_deal_date": "COALESCE(ts.latest_deal_date, '')",
            "price_per_py": "COALESCE(ls.price_per_py, 0)",
            "nearest_station_dist": "COALESCE(cns.distance_m, 999999999)",
            "nearest_school_dist": "COALESCE(cnsch.distance_m, 999999999)",
        }
        order_column = sort_columns.get(sort_by, "c.name")
        if sort_by == "nearest_station_dist" and not has_nearest_table:
            order_column = "c.name"
        if sort_by == "nearest_school_dist" and not has_nearest_school_table:
            order_column = "c.name"
        direction = "DESC" if str(sort_order).lower() == "desc" else "ASC"

        cte_sql = f"""
        WITH tx_stats AS (
            SELECT
                apt_seq,
                COUNT(*) AS tx_count,
                AVG(deal_amount) AS avg_deal_amount,
                MIN(deal_amount) AS min_deal_amount,
                MAX(deal_amount) AS max_deal_amount,
                MAX(deal_date) AS latest_deal_date
            FROM transactions
            WHERE apt_seq IS NOT NULL
              AND is_canceled = 0
            GROUP BY apt_seq
        ),
        latest_tx AS (
            SELECT
                t.apt_seq,
                t.deal_amount AS latest_deal_amount,
                ROW_NUMBER() OVER (
                    PARTITION BY t.apt_seq
                    ORDER BY t.deal_date DESC
                ) AS rn
            FROM transactions t
            WHERE t.apt_seq IS NOT NULL
              AND t.is_canceled = 0
        ),
        latest_stats AS (
            SELECT
                cms.apt_seq,
                cms.yyyymm,
                cms.area_bucket,
                cms.price_per_py,
                cms.tx_count,
                ROW_NUMBER() OVER (
                    PARTITION BY cms.apt_seq
                    ORDER BY cms.yyyymm DESC, cms.tx_count DESC
                ) AS rn
            FROM complex_monthly_stats cms
            {area_filter_sql}
        )
        """

        query = (
            cte_sql
            + f"""
        SELECT
            c.apt_seq,
            c.name,
            c.lawd_cd,
            c.umd_cd,
            c.build_year,
            c.address,
            c.road_address,
            c.latitude,
            c.longitude,
            COALESCE(ts.tx_count, 0) AS tx_count,
            ts.avg_deal_amount,
            ts.min_deal_amount,
            ts.max_deal_amount,
            ts.latest_deal_date,
            lt.latest_deal_amount,
            ls.yyyymm AS latest_stats_month,
            ls.area_bucket AS latest_area_bucket,
            ls.price_per_py,
            ls.tx_count AS latest_area_tx_count,
            {nearest_select_sql},
            {nearest_school_select_sql}
        FROM complexes c
        LEFT JOIN tx_stats ts ON ts.apt_seq = c.apt_seq
        LEFT JOIN latest_tx lt ON lt.apt_seq = c.apt_seq AND lt.rn = 1
        LEFT JOIN latest_stats ls ON ls.apt_seq = c.apt_seq AND ls.rn = 1
        {nearest_join_sql}
        {nearest_school_join_sql}
        WHERE {where_sql}
        ORDER BY {order_column} {direction}, c.name ASC
        LIMIT ? OFFSET ?
        """
        )

        count_query = (
            cte_sql
            + f"""
        SELECT COUNT(*) AS total
        FROM complexes c
        LEFT JOIN tx_stats ts ON ts.apt_seq = c.apt_seq
        LEFT JOIN latest_stats ls ON ls.apt_seq = c.apt_seq AND ls.rn = 1
        {nearest_join_sql}
        {nearest_school_join_sql}
        WHERE {where_sql}
        """
        )

        cur = conn.cursor()
        cur.execute(query, [*cte_params, *where_params, limit, offset])
        items = [dict(row) for row in cur.fetchall()]
        for row in items:
            row["latest_area_bucket_label"] = get_area_bucket_label(row["latest_area_bucket"]) if row.get("latest_area_bucket") else "-"

        cur.execute(count_query, [*cte_params, *where_params])
        total = int(cur.fetchone()["total"])

        return {
            "items": items,
            "total": total,
            "limit": limit,
            "offset": offset,
            "not_ready": False,
        }
    finally:
        conn.close()


def get_apartment_detail(db_path: str, apt_seq: str) -> dict[str, Any] | None:
    conn = _connect(db_path)
    try:
        if not _table_exists(conn, "complexes"):
            return None

        cur = conn.cursor()
        cur.execute("SELECT * FROM complexes WHERE apt_seq = ?", (apt_seq,))
        base = cur.fetchone()
        if not base:
            return None

        detail = dict(base)

        raw_links = detail.get("external_links")
        if raw_links:
            try:
                detail["external_links_obj"] = json.loads(raw_links)
            except json.JSONDecodeError:
                detail["external_links_obj"] = {}
        else:
            detail["external_links_obj"] = {}

        cur.execute(
            """
            SELECT
                COUNT(*) AS tx_count,
                AVG(deal_amount) AS avg_deal_amount,
                MIN(deal_amount) AS min_deal_amount,
                MAX(deal_amount) AS max_deal_amount,
                MAX(deal_date) AS latest_deal_date,
                MIN(deal_date) AS oldest_deal_date
            FROM transactions
            WHERE apt_seq = ?
              AND is_canceled = 0
            """,
            (apt_seq,),
        )
        tx_stats = cur.fetchone()
        if tx_stats:
            detail.update(dict(tx_stats))

        if _table_exists(conn, "complex_nearest_station"):
            cur.execute(
                """
                SELECT
                    station_id,
                    station_name,
                    line_name,
                    distance_m,
                    station_latitude,
                    station_longitude,
                    computed_at
                FROM complex_nearest_station
                WHERE apt_seq = ?
                """,
                (apt_seq,),
            )
            nearest_station = cur.fetchone()
            detail["nearest_station"] = dict(nearest_station) if nearest_station else None
        else:
            detail["nearest_station"] = None

        if _table_exists(conn, "complex_nearest_school"):
            cur.execute(
                """
                SELECT
                    school_id,
                    school_name,
                    school_level,
                    student_count,
                    class_count,
                    distance_m,
                    school_latitude,
                    school_longitude,
                    computed_at
                FROM complex_nearest_school
                WHERE apt_seq = ?
                """,
                (apt_seq,),
            )
            nearest_school = cur.fetchone()
            detail["nearest_school"] = dict(nearest_school) if nearest_school else None
        else:
            detail["nearest_school"] = None

        cur.execute(
            """
            SELECT
                yyyymm,
                area_bucket,
                tx_count,
                avg_price,
                median_price,
                price_per_py,
                min_price,
                max_price
            FROM complex_monthly_stats
            WHERE apt_seq = ?
            ORDER BY yyyymm DESC, area_bucket
            LIMIT 60
            """,
            (apt_seq,),
        )
        monthly_stats = [dict(row) for row in cur.fetchall()]
        for row in monthly_stats:
            row["area_bucket_label"] = get_area_bucket_label(row["area_bucket"])
        detail["monthly_stats"] = monthly_stats

        cur.execute(
            """
            SELECT
                deal_date,
                deal_ym,
                deal_amount,
                exclu_use_ar,
                floor,
                umd_nm,
                apt_dong
            FROM transactions
            WHERE apt_seq = ?
              AND is_canceled = 0
            ORDER BY deal_date DESC
            LIMIT 30
            """,
            (apt_seq,),
        )
        detail["recent_transactions"] = [dict(row) for row in cur.fetchall()]

        return detail
    finally:
        conn.close()


def get_compare_snapshot(
    db_path: str,
    apt_ids: list[str],
    yyyymm: str | None = None,
) -> dict[str, Any]:
    selected_ids: list[str] = []
    for apt_id in apt_ids:
        token = apt_id.strip()
        if token and token not in selected_ids:
            selected_ids.append(token)
    selected_ids = selected_ids[:10]

    if not selected_ids:
        return {
            "apt_ids": [],
            "target_yyyymm": yyyymm,
            "complexes": [],
            "rows": [],
            "rows_by_area": {},
            "error": "empty_ids",
        }

    conn = _connect(db_path)
    try:
        if not _table_exists(conn, "complexes"):
            return {
                "apt_ids": selected_ids,
                "target_yyyymm": yyyymm,
                "complexes": [],
                "rows": [],
                "rows_by_area": {},
                "error": "complexes_not_ready",
            }

        placeholders = ",".join(["?"] * len(selected_ids))
        cur = conn.cursor()

        target_yyyymm = yyyymm
        if not target_yyyymm and _table_exists(conn, "complex_monthly_stats"):
            cur.execute(
                f"""
                SELECT MAX(yyyymm) AS max_yyyymm
                FROM complex_monthly_stats
                WHERE apt_seq IN ({placeholders})
                """,
                selected_ids,
            )
            row = cur.fetchone()
            target_yyyymm = row["max_yyyymm"] if row else None

        cur.execute(
            f"""
            WITH tx_stats AS (
                SELECT
                    apt_seq,
                    COUNT(*) AS tx_count,
                    AVG(deal_amount) AS avg_deal_amount,
                    MIN(deal_amount) AS min_deal_amount,
                    MAX(deal_amount) AS max_deal_amount,
                    MAX(deal_date) AS latest_deal_date
                FROM transactions
                WHERE apt_seq IN ({placeholders})
                  AND is_canceled = 0
                GROUP BY apt_seq
            )
            SELECT
                c.apt_seq,
                c.name,
                c.lawd_cd,
                c.umd_cd,
                c.build_year,
                c.address,
                c.road_address,
                ts.tx_count,
                ts.avg_deal_amount,
                ts.min_deal_amount,
                ts.max_deal_amount,
                ts.latest_deal_date
            FROM complexes c
            LEFT JOIN tx_stats ts ON ts.apt_seq = c.apt_seq
            WHERE c.apt_seq IN ({placeholders})
            ORDER BY c.name
            """,
            [*selected_ids, *selected_ids],
        )
        complexes = [dict(row) for row in cur.fetchall()]

        rows: list[dict[str, Any]] = []
        if target_yyyymm and _table_exists(conn, "complex_monthly_stats"):
            cur.execute(
                f"""
                SELECT
                    cms.apt_seq,
                    c.name AS apt_nm,
                    cms.yyyymm,
                    cms.area_bucket,
                    cms.tx_count,
                    cms.avg_price,
                    cms.median_price,
                    cms.price_per_py,
                    cms.min_price,
                    cms.max_price
                FROM complex_monthly_stats cms
                JOIN complexes c ON c.apt_seq = cms.apt_seq
                WHERE cms.apt_seq IN ({placeholders})
                  AND cms.yyyymm = ?
                ORDER BY cms.area_bucket, cms.price_per_py DESC
                """,
                [*selected_ids, target_yyyymm],
            )
            rows = [dict(row) for row in cur.fetchall()]
            for row in rows:
                row["area_bucket_label"] = get_area_bucket_label(row["area_bucket"])

        rows_by_area: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            label = row.get("area_bucket_label") or row.get("area_bucket") or "기타"
            rows_by_area.setdefault(label, []).append(row)

        return {
            "apt_ids": selected_ids,
            "target_yyyymm": target_yyyymm,
            "complexes": complexes,
            "rows": rows,
            "rows_by_area": rows_by_area,
            "error": None,
        }
    finally:
        conn.close()


def find_custom_matches(
    db_path: str,
    *,
    area_bucket: str | None = None,
    region_type: str = "sgg",
    region_code: str | None = None,
    age_min: int | None = None,
    age_max: int | None = None,
    percentile: int = 10,
    months: int = 12,
    min_transactions: int = 2,
    limit: int = 50,
) -> list[dict[str, Any]]:
    rows = find_undervalued_complexes(
        db_path=db_path,
        area_bucket=area_bucket,
        region_type=region_type,
        region_code=region_code,
        age_min=age_min,
        age_max=age_max,
        percentile=percentile,
        months=months,
        min_transactions=min_transactions,
    )

    for row in rows:
        bucket = str(row.get("area_bucket") or "")
        row["area_bucket_label"] = get_area_bucket_label(bucket) if bucket else "-"

    apt_ids = [str(row.get("apt_seq") or "").strip() for row in rows if row.get("apt_seq")]
    apt_ids = [apt_id for apt_id in apt_ids if apt_id]
    nearest_map: dict[str, dict[str, Any]] = {}
    nearest_school_map: dict[str, dict[str, Any]] = {}
    if apt_ids:
        conn = _connect(db_path)
        try:
            if _table_exists(conn, "complex_nearest_station"):
                placeholders = ",".join(["?"] * len(apt_ids))
                cur = conn.cursor()
                cur.execute(
                    f"""
                    SELECT apt_seq, station_name, line_name, distance_m
                    FROM complex_nearest_station
                    WHERE apt_seq IN ({placeholders})
                    """,
                    apt_ids,
                )
                nearest_map = {str(r["apt_seq"]): dict(r) for r in cur.fetchall()}

            if _table_exists(conn, "complex_nearest_school"):
                placeholders = ",".join(["?"] * len(apt_ids))
                cur = conn.cursor()
                cur.execute(
                    f"""
                    SELECT apt_seq, school_name, school_level, student_count, distance_m
                    FROM complex_nearest_school
                    WHERE apt_seq IN ({placeholders})
                    """,
                    apt_ids,
                )
                nearest_school_map = {str(r["apt_seq"]): dict(r) for r in cur.fetchall()}
        finally:
            conn.close()

        for row in rows:
            nearest = nearest_map.get(str(row.get("apt_seq") or ""))
            if nearest:
                row["nearest_station_name"] = nearest.get("station_name")
                row["nearest_station_line"] = nearest.get("line_name")
                row["nearest_station_dist_m"] = nearest.get("distance_m")
            else:
                row["nearest_station_name"] = None
                row["nearest_station_line"] = None
                row["nearest_station_dist_m"] = None

            nearest_school = nearest_school_map.get(str(row.get("apt_seq") or ""))
            if nearest_school:
                row["nearest_school_name"] = nearest_school.get("school_name")
                row["nearest_school_level"] = nearest_school.get("school_level")
                row["nearest_school_student_count"] = nearest_school.get("student_count")
                row["nearest_school_dist_m"] = nearest_school.get("distance_m")
            else:
                row["nearest_school_name"] = None
                row["nearest_school_level"] = None
                row["nearest_school_student_count"] = None
                row["nearest_school_dist_m"] = None

    for row in rows:
        percentile_rank = float(row.get("percentile_rank") or 100.0)
        percentile_score = max(0.0, 100.0 - percentile_rank)
        nearest_station_dist_m = row.get("nearest_station_dist_m")
        distance_bonus = _station_distance_bonus(float(nearest_station_dist_m)) if nearest_station_dist_m is not None else 0.0
        nearest_school_dist_m = row.get("nearest_school_dist_m")
        school_bonus = _school_distance_bonus(float(nearest_school_dist_m)) if nearest_school_dist_m is not None else 0.0
        tx_bonus = min(float(row.get("total_tx_count") or 0.0), 20.0) * 0.25
        finder_score = percentile_score + distance_bonus + school_bonus + tx_bonus

        row["finder_score"] = round(finder_score, 2)
        row["finder_percentile_score"] = round(percentile_score, 2)
        row["finder_station_bonus"] = round(distance_bonus, 2)
        row["finder_school_bonus"] = round(school_bonus, 2)

    rows.sort(
        key=lambda row: (
            -float(row.get("finder_score") or 0.0),
            float(row.get("percentile_rank") or 9999.0),
            float(row.get("avg_price_per_py") or 9999999999.0),
            str(row.get("apt_nm") or ""),
        )
    )

    deduped_rows: list[dict[str, Any]] = []
    deduped_by_apt: dict[str, dict[str, Any]] = {}
    for row in rows:
        apt_seq = str(row.get("apt_seq") or "").strip()
        if not apt_seq:
            continue

        existing = deduped_by_apt.get(apt_seq)
        if existing is None:
            row["match_count"] = 1
            bucket = str(row.get("area_bucket") or "").strip()
            row["matched_area_buckets"] = [bucket] if bucket else []
            deduped_by_apt[apt_seq] = row
            deduped_rows.append(row)
            continue

        existing["match_count"] = int(existing.get("match_count") or 1) + 1
        bucket = str(row.get("area_bucket") or "").strip()
        matched_buckets = existing.get("matched_area_buckets")
        if not isinstance(matched_buckets, list):
            matched_buckets = []
            existing["matched_area_buckets"] = matched_buckets
        if bucket and bucket not in matched_buckets:
            matched_buckets.append(bucket)

    rows = deduped_rows

    if limit > 0:
        return rows[:limit]
    return rows


def detect_file_kind(file_name: str) -> str:
    suffix = Path(file_name).suffix.lower()
    if suffix in IMAGE_EXTENSIONS:
        return "image"
    if suffix in TEXT_EXTENSIONS:
        return "text"
    return "other"


def resolve_report_file(reports_dir: str, file_name: str) -> Path:
    if not file_name or Path(file_name).name != file_name:
        raise ValueError("invalid file name")

    root = Path(reports_dir).resolve()
    target = (root / file_name).resolve()

    if target.parent != root:
        raise ValueError("invalid file path")

    if not target.exists() or not target.is_file():
        raise FileNotFoundError(file_name)

    return target


def list_report_files(reports_dir: str, limit: int = 100) -> list[dict[str, Any]]:
    root = Path(reports_dir)
    if not root.exists() or not root.is_dir():
        return []

    files = [path for path in root.iterdir() if path.is_file()]
    files.sort(key=lambda path: path.stat().st_mtime, reverse=True)

    result: list[dict[str, Any]] = []
    for path in files[:limit]:
        stat = path.stat()
        result.append(
            {
                "name": path.name,
                "kind": detect_file_kind(path.name),
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            }
        )
    return result


def read_text_report(reports_dir: str, file_name: str, max_chars: int = 30000) -> str:
    path = resolve_report_file(reports_dir, file_name)
    if detect_file_kind(path.name) != "text":
        raise ValueError("not a text report")

    text = path.read_text(encoding="utf-8", errors="replace")
    if len(text) <= max_chars:
        return text

    suffix = "\n\n... (truncated)"
    return text[: max_chars - len(suffix)] + suffix


def get_dashboard_snapshot(db_path: str, recent_months: int = 6) -> dict[str, Any]:
    latest_yyyymm: str | None = None
    latest_counts = {"success": 0, "partial": 0, "failed": 0}
    latest_reason_counts: list[dict[str, Any]] = []
    recent_status_rows: list[dict[str, Any]] = []

    conn = _connect(db_path)
    try:
        cur = conn.cursor()

        cur.execute("SELECT MAX(yyyymm) AS latest_yyyymm FROM ingestion_month_status")
        latest = cur.fetchone()
        latest_yyyymm = latest["latest_yyyymm"] if latest else None

        if latest_yyyymm:
            cur.execute(
                """
                SELECT status, COUNT(*) AS cnt
                FROM ingestion_month_status
                WHERE yyyymm = ?
                GROUP BY status
                """,
                (latest_yyyymm,),
            )
            for row in cur.fetchall():
                if row["status"] in latest_counts:
                    latest_counts[row["status"]] = row["cnt"]

            latest_total = sum(latest_counts.values())

            cur.execute(
                """
                SELECT COALESCE(status_reason, '(null)') AS status_reason, COUNT(*) AS cnt
                FROM ingestion_month_status
                WHERE yyyymm = ?
                GROUP BY COALESCE(status_reason, '(null)')
                ORDER BY cnt DESC, status_reason
                """,
                (latest_yyyymm,),
            )
            latest_reason_counts = [
                {"status_reason": row["status_reason"], "count": row["cnt"]}
                for row in cur.fetchall()
            ]
        else:
            latest_total = 0

        cur.execute(
            """
            SELECT
                yyyymm,
                SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) AS success_count,
                SUM(CASE WHEN status = 'partial' THEN 1 ELSE 0 END) AS partial_count,
                SUM(CASE WHEN status = 'failed' THEN 1 ELSE 0 END) AS failed_count
            FROM ingestion_month_status
            GROUP BY yyyymm
            ORDER BY yyyymm DESC
            LIMIT ?
            """,
            (recent_months,),
        )

        recent_rows = [dict(row) for row in cur.fetchall()]
        recent_status_rows = list(reversed(recent_rows))

        return {
            "latest_yyyymm": latest_yyyymm,
            "latest_counts": latest_counts,
            "latest_total": latest_total,
            "latest_reason_counts": latest_reason_counts,
            "recent_status_rows": recent_status_rows,
        }
    finally:
        conn.close()


def query_ingestion_status(
    db_path: str,
    start_yyyymm: str | None = None,
    end_yyyymm: str | None = None,
    status: str | None = None,
    status_reason: str | None = None,
    limit: int = 500,
) -> list[dict[str, Any]]:
    where_clauses: list[str] = []
    params: list[object] = []

    if start_yyyymm:
        where_clauses.append("ims.yyyymm >= ?")
        params.append(start_yyyymm)

    if end_yyyymm:
        where_clauses.append("ims.yyyymm <= ?")
        params.append(end_yyyymm)

    if status:
        where_clauses.append("ims.status = ?")
        params.append(status)

    if status_reason:
        where_clauses.append("COALESCE(ims.status_reason, '') = ?")
        params.append(status_reason)

    where_sql = ""
    if where_clauses:
        where_sql = "WHERE " + " AND ".join(where_clauses)

    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        query = f"""
        SELECT
            ims.yyyymm,
            ims.lawd_cd,
            COALESCE(r.region_name, '(unknown)') AS region_name,
            ims.status,
            COALESCE(ims.status_reason, '') AS status_reason,
            ims.expected_total,
            ims.raw_items_count,
            ims.fetched_rows,
            ims.last_run_at,
            ims.error_msg
        FROM ingestion_month_status ims
        LEFT JOIN regions r ON r.lawd_cd = ims.lawd_cd
        {where_sql}
        ORDER BY ims.yyyymm DESC, ims.lawd_cd
        LIMIT ?
        """
        params.append(limit)
        cur.execute(query, params)
        return [dict(row) for row in cur.fetchall()]
    finally:
        conn.close()
