# -*- coding: utf-8 -*-
"""JSON API 라우트 (/health, /api/*)."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from starlette.requests import Request

from ..data_service import (
    find_custom_matches,
    get_apartment_detail,
    get_compare_snapshot,
    search_apartments,
)
from ..helpers import _normalize_ids, _parse_int, _parse_optional_float, _parse_optional_int, _split_codes

router = APIRouter()


@router.get("/health")
def health_check(request: Request):
    state = request.app.state
    return {
        "ok": True,
        "db_path": state.db_path,
        "reports_dir": state.reports_dir,
        "job_logs_dir": state.job_logs_dir,
    }


@router.get("/api/apartments")
def api_apartments(
    request: Request,
    q: str | None = Query(default=None),
    region_code: str | None = Query(default=None),
    build_year_min: str | None = Query(default=None),
    build_year_max: str | None = Query(default=None),
    min_tx_count: str | None = Query(default="0"),
    min_avg_deal_amount: str | None = Query(default=None),
    max_avg_deal_amount: str | None = Query(default=None),
    min_price_per_py: str | None = Query(default=None),
    max_price_per_py: str | None = Query(default=None),
    area_bucket: str | None = Query(default=None),
    has_coords_only: bool = Query(default=False),
    min_lat: str | None = Query(default=None),
    max_lat: str | None = Query(default=None),
    min_lng: str | None = Query(default=None),
    max_lng: str | None = Query(default=None),
    sort_by: str = Query(default="name"),
    sort_order: str = Query(default="asc"),
    limit: str | None = Query(default="20"),
    offset: str | None = Query(default="0"),
):
    state = request.app.state
    build_year_min_i = _parse_optional_int(build_year_min, minimum=1900, maximum=2100)
    build_year_max_i = _parse_optional_int(build_year_max, minimum=1900, maximum=2100)
    min_avg_deal_amount_i = _parse_optional_int(min_avg_deal_amount, minimum=0)
    max_avg_deal_amount_i = _parse_optional_int(max_avg_deal_amount, minimum=0)
    min_price_per_py_i = _parse_optional_int(min_price_per_py, minimum=0)
    max_price_per_py_i = _parse_optional_int(max_price_per_py, minimum=0)
    min_tx_count_i = _parse_int(min_tx_count, default=0, minimum=0, maximum=100000)
    limit_i = _parse_int(limit, default=20, minimum=1, maximum=300)
    offset_i = _parse_int(offset, default=0, minimum=0, maximum=100000)

    min_lat_f = _parse_optional_float(min_lat, minimum=-90.0, maximum=90.0)
    max_lat_f = _parse_optional_float(max_lat, minimum=-90.0, maximum=90.0)
    min_lng_f = _parse_optional_float(min_lng, minimum=-180.0, maximum=180.0)
    max_lng_f = _parse_optional_float(max_lng, minimum=-180.0, maximum=180.0)

    has_bounds = None not in (min_lat_f, max_lat_f, min_lng_f, max_lng_f)
    if has_bounds:
        assert min_lat_f is not None and max_lat_f is not None
        assert min_lng_f is not None and max_lng_f is not None
        south = min(min_lat_f, max_lat_f)
        north = max(min_lat_f, max_lat_f)
        west = min(min_lng_f, max_lng_f)
        east = max(min_lng_f, max_lng_f)
    else:
        south = None
        north = None
        west = None
        east = None

    return search_apartments(
        state.db_path,
        q=q,
        region_code=region_code,
        build_year_min=build_year_min_i,
        build_year_max=build_year_max_i,
        min_tx_count=min_tx_count_i,
        min_avg_deal_amount=min_avg_deal_amount_i,
        max_avg_deal_amount=max_avg_deal_amount_i,
        min_price_per_py=min_price_per_py_i,
        max_price_per_py=max_price_per_py_i,
        area_bucket=area_bucket,
        has_coords_only=has_coords_only or has_bounds,
        min_lat=south,
        max_lat=north,
        min_lng=west,
        max_lng=east,
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit_i,
        offset=offset_i,
    )


@router.get("/api/apartments/{apt_seq}")
def api_apartment_detail(request: Request, apt_seq: str):
    detail = get_apartment_detail(request.app.state.db_path, apt_seq)
    if not detail:
        raise HTTPException(status_code=404, detail="apartment not found")
    return detail


@router.get("/api/compare")
def api_compare(request: Request, apt_ids: str | None = Query(default=None), yyyymm: str | None = Query(default=None)):
    ids_from_query = list(request.query_params.getlist("apt_seq"))
    ids_from_input = _split_codes(apt_ids)
    selected_ids = _normalize_ids([*ids_from_query, *ids_from_input])
    return get_compare_snapshot(request.app.state.db_path, selected_ids, yyyymm=yyyymm)


@router.get("/api/finder")
def api_finder(
    request: Request,
    area_bucket: str | None = Query(default=None),
    region_type: str = Query(default="sgg"),
    region_code: str | None = Query(default=None),
    age_min: str | None = Query(default=None),
    age_max: str | None = Query(default=None),
    percentile: str | None = Query(default="10"),
    months: str | None = Query(default="12"),
    min_transactions: str | None = Query(default="2"),
    limit: str | None = Query(default="50"),
):
    age_min_i = _parse_optional_int(age_min, minimum=0, maximum=100)
    age_max_i = _parse_optional_int(age_max, minimum=0, maximum=100)
    percentile_i = _parse_int(percentile, default=10, minimum=1, maximum=100)
    months_i = _parse_int(months, default=12, minimum=1, maximum=48)
    min_transactions_i = _parse_int(min_transactions, default=2, minimum=1, maximum=1000)
    limit_i = _parse_int(limit, default=50, minimum=1, maximum=200)

    rows = find_custom_matches(
        request.app.state.db_path,
        area_bucket=area_bucket,
        region_type=region_type,
        region_code=region_code,
        age_min=age_min_i,
        age_max=age_max_i,
        percentile=percentile_i,
        months=months_i,
        min_transactions=min_transactions_i,
        limit=limit_i,
    )
    return {"count": len(rows), "items": rows}
