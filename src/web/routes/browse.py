# -*- coding: utf-8 -*-
"""탐색 HTML 페이지 라우트."""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.requests import Request

from ..data_service import (
    find_custom_matches,
    get_apartment_detail,
    get_area_bucket_options,
    get_compare_snapshot,
    has_complexes_data,
    list_region_options,
    search_apartments,
)
from ..helpers import (
    _build_search_url,
    _normalize_ids,
    _parse_int,
    _parse_optional_float,
    _parse_optional_int,
    _split_codes,
)

router = APIRouter()


@router.get("/", response_class=HTMLResponse)
def root():
    return RedirectResponse(url="/map", status_code=307)


@router.get("/map", response_class=HTMLResponse)
def map_browse(
    request: Request,
    q: str | None = Query(default=None),
    region_code: str | None = Query(default=None),
    area_bucket: str | None = Query(default=None),
    min_tx_count: str | None = Query(default="0"),
    sort_by: str = Query(default="latest_deal_date"),
    sort_order: str = Query(default="desc"),
    limit: str | None = Query(default="80"),
    build_year_min: str | None = Query(default=None),
    build_year_max: str | None = Query(default=None),
    min_avg_deal_amount: str | None = Query(default=None),
    max_avg_deal_amount: str | None = Query(default=None),
    min_price_per_py: str | None = Query(default=None),
    max_price_per_py: str | None = Query(default=None),
):
    state = request.app.state
    build_year_min_i = _parse_optional_int(build_year_min, minimum=1900, maximum=2100)
    build_year_max_i = _parse_optional_int(build_year_max, minimum=1900, maximum=2100)
    min_avg_deal_amount_i = _parse_optional_int(min_avg_deal_amount, minimum=0)
    max_avg_deal_amount_i = _parse_optional_int(max_avg_deal_amount, minimum=0)
    min_price_per_py_i = _parse_optional_int(min_price_per_py, minimum=0)
    max_price_per_py_i = _parse_optional_int(max_price_per_py, minimum=0)
    min_tx_count_i = _parse_int(min_tx_count, default=0, minimum=0, maximum=100000)
    limit_i = _parse_int(limit, default=80, minimum=10, maximum=300)

    allowed_sorts = {
        "latest_deal_date",
        "tx_count",
        "avg_deal_amount",
        "price_per_py",
        "name",
        "build_year",
        "nearest_station_dist",
        "nearest_school_dist",
    }
    normalized_sort_by = sort_by if sort_by in allowed_sorts else "latest_deal_date"
    normalized_sort_order = "desc" if str(sort_order).lower() == "desc" else "asc"

    filters = {
        "q": q or "",
        "region_code": region_code or state.default_region_code,
        "area_bucket": area_bucket or "",
        "min_tx_count": min_tx_count_i,
        "sort_by": normalized_sort_by,
        "sort_order": normalized_sort_order,
        "limit": limit_i,
        "build_year_min": build_year_min_i,
        "build_year_max": build_year_max_i,
        "min_avg_deal_amount": min_avg_deal_amount_i,
        "max_avg_deal_amount": max_avg_deal_amount_i,
        "min_price_per_py": min_price_per_py_i,
        "max_price_per_py": max_price_per_py_i,
    }

    return state.templates.TemplateResponse(request, "map.html", {
        "request": request,
        "filters": filters,
        "area_bucket_options": get_area_bucket_options(),
        "region_options": list_region_options(state.db_path, limit=300),
        "default_region_code": state.default_region_code,
        "map": {
            "zoom": state.map_zoom,
            "height_px": max(360, state.map_height_px + 180),
            "tile_url": state.map_tile_url,
            "tile_attribution": state.map_tile_attribution,
            "default_lat": state.map_default_lat,
            "default_lng": state.map_default_lng,
        },
    })


@router.get("/search", response_class=HTMLResponse)
def apartment_search(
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
    sort_by: str = Query(default="name"),
    sort_order: str = Query(default="asc"),
    limit: str | None = Query(default="20"),
    offset: str | None = Query(default="0"),
):
    state = request.app.state
    has_submitted = bool(request.query_params)

    build_year_min_i = _parse_optional_int(build_year_min, minimum=1900, maximum=2100)
    build_year_max_i = _parse_optional_int(build_year_max, minimum=1900, maximum=2100)
    min_avg_deal_amount_i = _parse_optional_int(min_avg_deal_amount, minimum=0)
    max_avg_deal_amount_i = _parse_optional_int(max_avg_deal_amount, minimum=0)
    min_price_per_py_i = _parse_optional_int(min_price_per_py, minimum=0)
    max_price_per_py_i = _parse_optional_int(max_price_per_py, minimum=0)
    min_tx_count_i = _parse_int(min_tx_count, default=0, minimum=0, maximum=100000)
    limit_i = _parse_int(limit, default=20, minimum=1, maximum=200)
    offset_i = _parse_int(offset, default=0, minimum=0, maximum=100000)

    if has_submitted:
        result = search_apartments(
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
            has_coords_only=has_coords_only,
            sort_by=sort_by,
            sort_order=sort_order,
            limit=limit_i,
            offset=offset_i,
        )
    else:
        result = {
            "items": [],
            "total": 0,
            "limit": limit_i,
            "offset": offset_i,
            "not_ready": not has_complexes_data(state.db_path),
        }

    advanced_open = any(
        value is not None
        for value in (
            build_year_min_i,
            build_year_max_i,
            min_avg_deal_amount_i,
            max_avg_deal_amount_i,
            min_price_per_py_i,
            max_price_per_py_i,
        )
    ) or has_coords_only

    filters = {
        "q": q or "",
        "region_code": region_code or (state.default_region_code if not has_submitted else ""),
        "build_year_min": build_year_min_i,
        "build_year_max": build_year_max_i,
        "min_tx_count": min_tx_count_i,
        "min_avg_deal_amount": min_avg_deal_amount_i,
        "max_avg_deal_amount": max_avg_deal_amount_i,
        "min_price_per_py": min_price_per_py_i,
        "max_price_per_py": max_price_per_py_i,
        "area_bucket": area_bucket or "",
        "has_coords_only": has_coords_only,
        "sort_by": sort_by,
        "sort_order": sort_order,
        "limit": limit_i,
        "offset": offset_i,
    }

    total_raw = result.get("total", 0)
    total = total_raw if isinstance(total_raw, int) else _parse_int(str(total_raw), default=0, minimum=0, maximum=10000000)
    prev_url = _build_search_url(filters, offset_i - limit_i) if has_submitted and offset_i > 0 else None
    next_url = _build_search_url(filters, offset_i + limit_i) if has_submitted and (offset_i + limit_i) < total else None

    return state.templates.TemplateResponse(request, "search.html", {
        "request": request,
        "rows": result["items"],
        "total": total,
        "filters": filters,
        "prev_url": prev_url,
        "next_url": next_url,
        "area_bucket_options": get_area_bucket_options(),
        "region_options": list_region_options(state.db_path, limit=300),
            "sort_options": [
                ("name", "이름"),
                ("build_year", "건축년도"),
                ("tx_count", "거래건수"),
                ("avg_deal_amount", "평균 거래가"),
                ("latest_deal_date", "최근 거래일"),
                ("price_per_py", "최신 평당가"),
                ("nearest_station_dist", "역까지 거리"),
                ("nearest_school_dist", "학교까지 거리"),
            ],
        "not_ready": result.get("not_ready", False),
        "advanced_open": advanced_open,
        "default_region_code": state.default_region_code,
        "has_submitted": has_submitted,
    })


@router.get("/apartments/{apt_seq}", response_class=HTMLResponse)
def apartment_detail(request: Request, apt_seq: str):
    state = request.app.state
    detail = get_apartment_detail(state.db_path, apt_seq)
    if not detail:
        raise HTTPException(status_code=404, detail="apartment not found")

    latitude = _parse_optional_float(detail.get("latitude"))
    longitude = _parse_optional_float(detail.get("longitude"))
    has_coords = latitude is not None and longitude is not None
    is_kakao_preferred = state.map_provider == "kakao"
    has_kakao_key = bool(state.kakao_map_app_key)
    render_provider = "kakao" if is_kakao_preferred and has_kakao_key else "leaflet"

    place_name = str(detail.get("name") or "아파트")
    place_name_q = quote(place_name)
    address_text = str(detail.get("road_address") or detail.get("address") or place_name)
    address_q = quote(address_text)

    map_meta = {
        "has_coords": has_coords,
        "lat": latitude,
        "lng": longitude,
        "zoom": state.map_zoom,
        "height_px": state.map_height_px,
        "tile_url": state.map_tile_url,
        "tile_attribution": state.map_tile_attribution,
        "render_provider": render_provider,
        "requested_provider": state.map_provider,
        "kakao_key_missing": is_kakao_preferred and not has_kakao_key,
        "kakao_map_app_key": state.kakao_map_app_key,
        "osm_url": (
            f"https://www.openstreetmap.org/?mlat={latitude:.6f}&mlon={longitude:.6f}#map={state.map_zoom}/{latitude:.6f}/{longitude:.6f}"
            if has_coords
            else None
        ),
        "kakao_url": (
            f"https://map.kakao.com/link/map/{place_name_q},{latitude:.6f},{longitude:.6f}"
            if has_coords
            else f"https://map.kakao.com/link/search/{address_q}"
        ),
        "naver_url": f"https://map.naver.com/p/search/{address_q}",
    }

    return state.templates.TemplateResponse(request, "apartment_detail.html", {
        "request": request,
        "detail": detail,
        "map": map_meta,
    })


@router.get("/compare", response_class=HTMLResponse)
def compare_page(request: Request, apt_ids: str | None = Query(default=None), yyyymm: str | None = Query(default=None)):
    state = request.app.state
    ids_from_query = list(request.query_params.getlist("apt_seq"))
    ids_from_input = _split_codes(apt_ids)
    selected_ids = _normalize_ids([*ids_from_query, *ids_from_input])

    compare = get_compare_snapshot(state.db_path, selected_ids, yyyymm=yyyymm)
    return state.templates.TemplateResponse(request, "compare.html", {
        "request": request,
        "compare": compare,
        "apt_ids_text": ",".join(selected_ids),
        "yyyymm": yyyymm or "",
    })


@router.get("/finder", response_class=HTMLResponse)
def finder_page(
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
    state = request.app.state
    if not request.query_params and not region_code:
        region_code = state.default_region_code

    age_min_i = _parse_optional_int(age_min, minimum=0, maximum=100)
    age_max_i = _parse_optional_int(age_max, minimum=0, maximum=100)
    percentile_i = _parse_int(percentile, default=10, minimum=1, maximum=100)
    months_i = _parse_int(months, default=12, minimum=1, maximum=48)
    min_transactions_i = _parse_int(min_transactions, default=2, minimum=1, maximum=1000)
    limit_i = _parse_int(limit, default=50, minimum=1, maximum=200)

    rows = find_custom_matches(
        state.db_path,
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

    finder_advanced_open = age_min_i is not None or age_max_i is not None

    return state.templates.TemplateResponse(request, "finder.html", {
        "request": request,
        "rows": rows,
        "filters": {
            "area_bucket": area_bucket or "",
            "region_type": region_type,
            "region_code": region_code or "",
            "age_min": age_min_i,
            "age_max": age_max_i,
            "percentile": percentile_i,
            "months": months_i,
            "min_transactions": min_transactions_i,
            "limit": limit_i,
        },
        "area_bucket_options": get_area_bucket_options(),
        "region_options": list_region_options(state.db_path, limit=300),
        "finder_advanced_open": finder_advanced_open,
        "default_region_code": state.default_region_code,
    })
