# -*- coding: utf-8 -*-
from __future__ import annotations

import importlib
import os
import secrets
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, urlencode

from starlette.requests import Request

from ..config import load_config
from ..regions import RegionManager
from .data_service import (
    detect_file_kind,
    find_custom_matches,
    get_apartment_detail,
    get_area_bucket_options,
    get_compare_snapshot,
    get_dashboard_snapshot,
    has_complexes_data,
    list_region_options,
    list_report_files,
    query_ingestion_status,
    read_text_report,
    resolve_report_file,
    search_apartments,
)
from .job_service import enqueue_job, ensure_job_runs_table, get_job_run, list_job_runs


TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def _resolve_rooted_path(project_root: Path, raw_path: str) -> str:
    path = Path(raw_path)
    if not path.is_absolute():
        path = project_root / path
    return str(path.resolve())


def _parse_int(raw_value: str | None, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(raw_value) if raw_value not in (None, "") else default
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def _parse_optional_int(raw_value: str | int | None, minimum: int | None = None, maximum: int | None = None) -> int | None:
    if raw_value is None:
        return None

    if isinstance(raw_value, int):
        value = raw_value
    else:
        text = str(raw_value).strip()
        if text == "":
            return None
        try:
            value = int(text)
        except ValueError:
            return None

    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _parse_optional_float(
    raw_value: Any,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    if raw_value in (None, ""):
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None

    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _split_codes(raw_value: str | None) -> list[str]:
    if not raw_value:
        return []
    normalized = raw_value.replace("\n", ",").replace(";", ",").replace(" ", ",")
    return [token.strip() for token in normalized.split(",") if token.strip()]


async def _read_form_values(request: Request) -> dict[str, str]:
    body = await request.body()
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    return {key: values[-1] for key, values in parsed.items()}


def _normalize_ids(raw_ids: list[str]) -> list[str]:
    deduped: list[str] = []
    for token in raw_ids:
        value = token.strip()
        if value and value not in deduped:
            deduped.append(value)
    return deduped


def _build_search_url(filters: dict[str, Any], offset: int) -> str:
    params: dict[str, Any] = {}
    for key, value in filters.items():
        if key == "offset":
            continue
        if value in (None, ""):
            continue
        if isinstance(value, bool):
            if value:
                params[key] = "true"
            continue
        params[key] = value
    params["offset"] = max(0, offset)
    return f"/search?{urlencode(params)}"


def create_app():
    fastapi_mod = importlib.import_module("fastapi")
    fastapi_responses = importlib.import_module("fastapi.responses")
    fastapi_security = importlib.import_module("fastapi.security")
    fastapi_templating = importlib.import_module("fastapi.templating")

    FastAPI = fastapi_mod.FastAPI
    HTTPException = fastapi_mod.HTTPException
    Depends = fastapi_mod.Depends
    Query = fastapi_mod.Query
    HTTPBasic = fastapi_security.HTTPBasic
    FileResponse = fastapi_responses.FileResponse
    HTMLResponse = fastapi_responses.HTMLResponse
    RedirectResponse = fastapi_responses.RedirectResponse
    Jinja2Templates = fastapi_templating.Jinja2Templates

    try:
        config = load_config()
    except ValueError:
        config = {"default_db_path": "data/apt.db"}

    project_root = Path(__file__).resolve().parents[2]
    db_path = _resolve_rooted_path(project_root, os.getenv("APT_WEB_DB_PATH", str(config["default_db_path"])))
    reports_dir = _resolve_rooted_path(project_root, os.getenv("APT_WEB_REPORTS_DIR", "reports"))
    job_logs_dir = _resolve_rooted_path(project_root, os.getenv("APT_WEB_JOB_LOGS_DIR", "data/jobs"))

    app = FastAPI(title="APT Local Finder", version="0.3.0")
    app.state.project_root = str(project_root)
    app.state.db_path = db_path
    app.state.reports_dir = reports_dir
    app.state.job_logs_dir = job_logs_dir
    app.state.default_region_code = (os.getenv("APT_WEB_DEFAULT_REGION_CODE", "11680") or "11680").strip() or "11680"
    map_provider = (os.getenv("APT_WEB_MAP_PROVIDER", "leaflet") or "leaflet").strip().lower()
    if map_provider not in {"leaflet", "kakao"}:
        map_provider = "leaflet"
    app.state.map_provider = map_provider
    app.state.map_zoom = _parse_int(os.getenv("APT_WEB_MAP_ZOOM", "15"), default=15, minimum=8, maximum=19)
    app.state.map_height_px = _parse_int(os.getenv("APT_WEB_MAP_HEIGHT_PX", "320"), default=320, minimum=200, maximum=800)
    app.state.map_tile_url = (
        os.getenv("APT_WEB_MAP_TILE_URL", "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png")
        or "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
    ).strip()
    app.state.map_tile_attribution = (
        os.getenv(
            "APT_WEB_MAP_TILE_ATTRIBUTION",
            '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors',
        )
        or '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors'
    ).strip()
    app.state.kakao_map_app_key = (os.getenv("APT_WEB_KAKAO_MAP_APP_KEY", "") or "").strip()
    app.state.map_default_lat = _parse_optional_float(os.getenv("APT_WEB_DEFAULT_LAT"), minimum=-90.0, maximum=90.0) or 37.4979
    app.state.map_default_lng = _parse_optional_float(os.getenv("APT_WEB_DEFAULT_LNG"), minimum=-180.0, maximum=180.0) or 127.0276
    app.state.admin_user = (os.getenv("APT_WEB_ADMIN_USER", "") or "").strip()
    app.state.admin_password = (os.getenv("APT_WEB_ADMIN_PASSWORD", "") or "").strip()
    app.state.templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    admin_security = HTTPBasic(auto_error=False)

    def _admin_auth_enabled() -> bool:
        return bool(app.state.admin_user and app.state.admin_password)

    def _require_admin(credentials=Depends(admin_security)):
        if not _admin_auth_enabled():
            return

        if credentials is None:
            raise HTTPException(
                status_code=401,
                detail="admin auth required",
                headers={"WWW-Authenticate": "Basic"},
            )

        username = str(getattr(credentials, "username", "") or "")
        password = str(getattr(credentials, "password", "") or "")
        if not (
            secrets.compare_digest(username, str(app.state.admin_user))
            and secrets.compare_digest(password, str(app.state.admin_password))
        ):
            raise HTTPException(
                status_code=401,
                detail="invalid admin credentials",
                headers={"WWW-Authenticate": "Basic"},
            )

    ensure_job_runs_table(app.state.db_path)

    @app.get("/health")
    def health_check():
        return {
            "ok": True,
            "db_path": app.state.db_path,
            "reports_dir": app.state.reports_dir,
            "job_logs_dir": app.state.job_logs_dir,
        }

    @app.get("/", response_class=HTMLResponse)
    def root():
        return RedirectResponse(url="/map", status_code=307)

    @app.get("/map", response_class=HTMLResponse)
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
            "region_code": region_code or app.state.default_region_code,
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

        return app.state.templates.TemplateResponse(request, "map.html", {
            "request": request,
            "filters": filters,
            "area_bucket_options": get_area_bucket_options(),
            "region_options": list_region_options(app.state.db_path, limit=300),
            "default_region_code": app.state.default_region_code,
            "map": {
                "zoom": app.state.map_zoom,
                "height_px": max(360, app.state.map_height_px + 180),
                "tile_url": app.state.map_tile_url,
                "tile_attribution": app.state.map_tile_attribution,
                "default_lat": app.state.map_default_lat,
                "default_lng": app.state.map_default_lng,
            },
        })

    @app.get("/search", response_class=HTMLResponse)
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
                app.state.db_path,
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
                "not_ready": not has_complexes_data(app.state.db_path),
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
            "region_code": region_code or (app.state.default_region_code if not has_submitted else ""),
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

        return app.state.templates.TemplateResponse(request, "search.html", {
            "request": request,
            "rows": result["items"],
            "total": total,
            "filters": filters,
            "prev_url": prev_url,
            "next_url": next_url,
            "area_bucket_options": get_area_bucket_options(),
            "region_options": list_region_options(app.state.db_path, limit=300),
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
            "default_region_code": app.state.default_region_code,
            "has_submitted": has_submitted,
        })

    @app.get("/apartments/{apt_seq}", response_class=HTMLResponse)
    def apartment_detail(request: Request, apt_seq: str):
        detail = get_apartment_detail(app.state.db_path, apt_seq)
        if not detail:
            raise HTTPException(status_code=404, detail="apartment not found")

        latitude = _parse_optional_float(detail.get("latitude"))
        longitude = _parse_optional_float(detail.get("longitude"))
        has_coords = latitude is not None and longitude is not None
        is_kakao_preferred = app.state.map_provider == "kakao"
        has_kakao_key = bool(app.state.kakao_map_app_key)
        render_provider = "kakao" if is_kakao_preferred and has_kakao_key else "leaflet"

        place_name = str(detail.get("name") or "아파트")
        place_name_q = quote(place_name)
        address_text = str(detail.get("road_address") or detail.get("address") or place_name)
        address_q = quote(address_text)

        map_meta = {
            "has_coords": has_coords,
            "lat": latitude,
            "lng": longitude,
            "zoom": app.state.map_zoom,
            "height_px": app.state.map_height_px,
            "tile_url": app.state.map_tile_url,
            "tile_attribution": app.state.map_tile_attribution,
            "render_provider": render_provider,
            "requested_provider": app.state.map_provider,
            "kakao_key_missing": is_kakao_preferred and not has_kakao_key,
            "kakao_map_app_key": app.state.kakao_map_app_key,
            "osm_url": (
                f"https://www.openstreetmap.org/?mlat={latitude:.6f}&mlon={longitude:.6f}#map={app.state.map_zoom}/{latitude:.6f}/{longitude:.6f}"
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

        return app.state.templates.TemplateResponse(request, "apartment_detail.html", {
            "request": request,
            "detail": detail,
            "map": map_meta,
        })

    @app.get("/compare", response_class=HTMLResponse)
    def compare_page(request: Request, apt_ids: str | None = Query(default=None), yyyymm: str | None = Query(default=None)):
        ids_from_query = list(request.query_params.getlist("apt_seq"))
        ids_from_input = _split_codes(apt_ids)
        selected_ids = _normalize_ids([*ids_from_query, *ids_from_input])

        compare = get_compare_snapshot(app.state.db_path, selected_ids, yyyymm=yyyymm)
        return app.state.templates.TemplateResponse(request, "compare.html", {
            "request": request,
            "compare": compare,
            "apt_ids_text": ",".join(selected_ids),
            "yyyymm": yyyymm or "",
        })

    @app.get("/finder", response_class=HTMLResponse)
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
        if not request.query_params and not region_code:
            region_code = app.state.default_region_code

        age_min_i = _parse_optional_int(age_min, minimum=0, maximum=100)
        age_max_i = _parse_optional_int(age_max, minimum=0, maximum=100)
        percentile_i = _parse_int(percentile, default=10, minimum=1, maximum=100)
        months_i = _parse_int(months, default=12, minimum=1, maximum=48)
        min_transactions_i = _parse_int(min_transactions, default=2, minimum=1, maximum=1000)
        limit_i = _parse_int(limit, default=50, minimum=1, maximum=200)

        rows = find_custom_matches(
            app.state.db_path,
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

        return app.state.templates.TemplateResponse(request, "finder.html", {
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
            "region_options": list_region_options(app.state.db_path, limit=300),
            "finder_advanced_open": finder_advanced_open,
            "default_region_code": app.state.default_region_code,
        })

    @app.get("/api/apartments")
    def api_apartments(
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
            app.state.db_path,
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

    @app.get("/api/apartments/{apt_seq}")
    def api_apartment_detail(apt_seq: str):
        detail = get_apartment_detail(app.state.db_path, apt_seq)
        if not detail:
            raise HTTPException(status_code=404, detail="apartment not found")
        return detail

    @app.get("/api/compare")
    def api_compare(request: Request, apt_ids: str | None = Query(default=None), yyyymm: str | None = Query(default=None)):
        ids_from_query = list(request.query_params.getlist("apt_seq"))
        ids_from_input = _split_codes(apt_ids)
        selected_ids = _normalize_ids([*ids_from_query, *ids_from_input])
        return get_compare_snapshot(app.state.db_path, selected_ids, yyyymm=yyyymm)

    @app.get("/api/finder")
    def api_finder(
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
            app.state.db_path,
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

    def _redirect_legacy(request: Request, target_path: str):
        query = request.url.query
        url = target_path if not query else f"{target_path}?{query}"
        return RedirectResponse(url=url, status_code=307)

    @app.get("/settings", response_class=HTMLResponse)
    def settings_home(request: Request, _admin=Depends(_require_admin)):
        snapshot = get_dashboard_snapshot(app.state.db_path)
        report_files = list_report_files(app.state.reports_dir, limit=12)
        return app.state.templates.TemplateResponse(request, "dashboard.html", {
            "request": request,
            "snapshot": snapshot,
            "report_files": report_files,
        })

    @app.get("/settings/ingestion-status", response_class=HTMLResponse)
    def settings_ingestion_status(
        request: Request,
        _admin=Depends(_require_admin),
        start_yyyymm: str | None = Query(default=None),
        end_yyyymm: str | None = Query(default=None),
        status: str | None = Query(default=None),
        status_reason: str | None = Query(default=None),
        limit: int = Query(default=300, ge=1, le=5000),
    ):
        rows = query_ingestion_status(
            app.state.db_path,
            start_yyyymm=start_yyyymm,
            end_yyyymm=end_yyyymm,
            status=status,
            status_reason=status_reason,
            limit=limit,
        )
        return app.state.templates.TemplateResponse(request, "ingestion_status.html", {
            "request": request,
            "rows": rows,
            "filters": {
                "start_yyyymm": start_yyyymm or "",
                "end_yyyymm": end_yyyymm or "",
                "status": status or "",
                "status_reason": status_reason or "",
                "limit": limit,
            },
            "status_options": ["", "success", "partial", "failed"],
        })

    @app.get("/settings/reports", response_class=HTMLResponse)
    def settings_reports(request: Request, _admin=Depends(_require_admin)):
        files = list_report_files(app.state.reports_dir, limit=300)
        return app.state.templates.TemplateResponse(request, "reports.html", {
            "request": request,
            "files": files,
        })

    @app.get("/settings/reports/view/{file_name}", response_class=HTMLResponse)
    def settings_report_view(request: Request, file_name: str, _admin=Depends(_require_admin)):
        try:
            file_path = resolve_report_file(app.state.reports_dir, file_name)
        except (ValueError, FileNotFoundError):
            raise HTTPException(status_code=404, detail="report file not found")

        kind = detect_file_kind(file_name)
        if kind == "image":
            return app.state.templates.TemplateResponse(request, "report_view.html", {
                "request": request,
                "file_name": file_name,
                "kind": kind,
                "raw_path": f"/settings/reports/raw/{file_name}",
                "text_preview": "",
            })

        if kind == "text":
            text_preview = read_text_report(app.state.reports_dir, file_name)
            return app.state.templates.TemplateResponse(request, "report_view.html", {
                "request": request,
                "file_name": file_name,
                "kind": kind,
                "raw_path": f"/settings/reports/raw/{file_name}",
                "text_preview": text_preview,
            })

        return app.state.templates.TemplateResponse(request, "report_view.html", {
            "request": request,
            "file_name": file_name,
            "kind": "other",
            "raw_path": f"/settings/reports/raw/{file_name}",
            "text_preview": f"미리보기를 지원하지 않는 파일 형식입니다: {file_path.suffix}",
        })

    @app.get("/settings/reports/raw/{file_name}")
    def settings_report_raw(file_name: str, _admin=Depends(_require_admin)):
        try:
            file_path = resolve_report_file(app.state.reports_dir, file_name)
        except (ValueError, FileNotFoundError):
            raise HTTPException(status_code=404, detail="report file not found")
        return FileResponse(file_path)

    @app.get("/settings/operations", response_class=HTMLResponse)
    def settings_operations(request: Request, _admin=Depends(_require_admin), msg: str = Query(default="")):
        jobs = list_job_runs(app.state.db_path, limit=100)
        return app.state.templates.TemplateResponse(request, "operations.html", {
            "request": request,
            "jobs": jobs,
            "msg": msg,
            "defaults": {
                "monthly_months_backfill": 3,
                "monthly_raw_xml": "drop",
                "monthly_num_of_rows": 1000,
                "rerun_limit": 1000,
                "rerun_raw_xml": "drop",
                "rerun_num_of_rows": 1000,
                "no_data_months": 3,
            },
        })

    @app.get("/settings/operations/jobs/{job_id}", response_class=HTMLResponse)
    def settings_operation_job_detail(request: Request, job_id: str, _admin=Depends(_require_admin)):
        job = get_job_run(app.state.db_path, job_id)
        if not job:
            raise HTTPException(status_code=404, detail="job not found")

        logs_root = Path(app.state.job_logs_dir).resolve()

        def _read_preview(log_path: str | None) -> str:
            if not log_path:
                return ""
            resolved = Path(log_path).resolve()
            if resolved.parent != logs_root or not resolved.exists():
                return ""
            return resolved.read_text(encoding="utf-8", errors="replace")[:40000]

        stdout_preview = _read_preview(job.get("stdout_path"))
        stderr_preview = _read_preview(job.get("stderr_path"))

        return app.state.templates.TemplateResponse(request, "operation_job_detail.html", {
            "request": request,
            "job": job,
            "stdout_preview": stdout_preview,
            "stderr_preview": stderr_preview,
        })

    @app.get("/dashboard", response_class=HTMLResponse)
    def dashboard_legacy(request: Request):
        return _redirect_legacy(request, "/settings")

    @app.get("/ingestion-status", response_class=HTMLResponse)
    def ingestion_status_legacy(request: Request):
        return _redirect_legacy(request, "/settings/ingestion-status")

    @app.get("/reports", response_class=HTMLResponse)
    def reports_legacy(request: Request):
        return _redirect_legacy(request, "/settings/reports")

    @app.get("/reports/view/{file_name}", response_class=HTMLResponse)
    def report_view_legacy(request: Request, file_name: str):
        return _redirect_legacy(request, f"/settings/reports/view/{file_name}")

    @app.get("/reports/raw/{file_name}")
    def report_raw_legacy(request: Request, file_name: str):
        return _redirect_legacy(request, f"/settings/reports/raw/{file_name}")

    @app.get("/operations", response_class=HTMLResponse)
    def operations_legacy(request: Request):
        return _redirect_legacy(request, "/settings/operations")

    @app.get("/operations/jobs/{job_id}", response_class=HTMLResponse)
    def operation_job_detail_legacy(request: Request, job_id: str):
        return _redirect_legacy(request, f"/settings/operations/jobs/{job_id}")

    def _redirect_with_message(message: str):
        return RedirectResponse(url=f"/settings/operations?{urlencode({'msg': message})}", status_code=303)

    @app.post("/operations/monthly-refresh")
    async def run_monthly_refresh(request: Request, _admin=Depends(_require_admin)):
        form = await _read_form_values(request)
        months_backfill = _parse_int(form.get("months_backfill"), 3, 1, 24)
        num_of_rows = _parse_int(form.get("num_of_rows"), 1000, 10, 10000)
        raw_xml = form.get("raw_xml", "drop")
        raw_xml = raw_xml if raw_xml in {"keep", "drop"} else "drop"
        regions = _split_codes(form.get("regions"))
        skip_no_data = form.get("skip_no_data_trend") == "on"
        no_data_export = (form.get("no_data_export") or "").strip()

        command = [
            sys.executable,
            str(Path(app.state.project_root) / "scripts" / "monthly_refresh.py"),
            "--db-path",
            app.state.db_path,
            "--months-backfill",
            str(months_backfill),
            "--raw-xml",
            raw_xml,
            "--num-of-rows",
            str(num_of_rows),
        ]
        if regions:
            command += ["--regions", *regions]
        if skip_no_data:
            command.append("--skip-no-data-trend")
        if no_data_export:
            command += ["--no-data-export", no_data_export]

        try:
            job_id = enqueue_job(
                app.state.db_path,
                job_type="monthly_refresh",
                command=command,
                params={
                    "months_backfill": months_backfill,
                    "raw_xml": raw_xml,
                    "regions": regions,
                    "num_of_rows": num_of_rows,
                    "skip_no_data_trend": skip_no_data,
                    "no_data_export": no_data_export,
                },
                workdir=app.state.project_root,
                logs_dir=app.state.job_logs_dir,
            )
        except RuntimeError as exc:
            return _redirect_with_message(f"실행 거절: {exc}")

        return _redirect_with_message(f"monthly_refresh queued ({job_id[:8]})")

    @app.post("/operations/rerun-incomplete")
    async def run_rerun_incomplete(request: Request, _admin=Depends(_require_admin)):
        form = await _read_form_values(request)
        limit = _parse_int(form.get("limit"), 1000, 1, 10000)
        num_of_rows = _parse_int(form.get("num_of_rows"), 1000, 10, 10000)
        raw_xml = form.get("raw_xml", "drop")
        raw_xml = raw_xml if raw_xml in {"keep", "drop"} else "drop"
        lawd_cd = (form.get("lawd_cd") or "").strip()

        command = [
            sys.executable,
            str(Path(app.state.project_root) / "scripts" / "rerun_incomplete_months.py"),
            "--db-path",
            app.state.db_path,
            "--limit",
            str(limit),
            "--raw-xml",
            raw_xml,
            "--num-of-rows",
            str(num_of_rows),
        ]
        if lawd_cd:
            command += ["--lawd-cd", lawd_cd]

        try:
            job_id = enqueue_job(
                app.state.db_path,
                job_type="rerun_incomplete",
                command=command,
                params={
                    "limit": limit,
                    "raw_xml": raw_xml,
                    "num_of_rows": num_of_rows,
                    "lawd_cd": lawd_cd,
                },
                workdir=app.state.project_root,
                logs_dir=app.state.job_logs_dir,
            )
        except RuntimeError as exc:
            return _redirect_with_message(f"실행 거절: {exc}")

        return _redirect_with_message(f"rerun_incomplete queued ({job_id[:8]})")

    @app.post("/operations/no-data-trend")
    async def run_no_data_trend(request: Request, _admin=Depends(_require_admin)):
        form = await _read_form_values(request)
        start_yyyymm = (form.get("start_yyyymm") or "").strip()
        end_yyyymm = (form.get("end_yyyymm") or "").strip()
        months = _parse_int(form.get("months"), 3, 1, 24)
        export_path = (form.get("export_path") or "").strip()
        fail_on_inconsistency = form.get("fail_on_inconsistency") == "on"

        command = [
            sys.executable,
            str(Path(app.state.project_root) / "scripts" / "no_data_trend.py"),
            "--db-path",
            app.state.db_path,
        ]
        if start_yyyymm and end_yyyymm:
            command += ["--start-yyyymm", start_yyyymm, "--end-yyyymm", end_yyyymm]
        else:
            command += ["--months", str(months)]

        if export_path:
            command += ["--export", export_path]
        if fail_on_inconsistency:
            command.append("--fail-on-inconsistency")

        try:
            job_id = enqueue_job(
                app.state.db_path,
                job_type="no_data_trend",
                command=command,
                params={
                    "start_yyyymm": start_yyyymm,
                    "end_yyyymm": end_yyyymm,
                    "months": months,
                    "export_path": export_path,
                    "fail_on_inconsistency": fail_on_inconsistency,
                },
                workdir=app.state.project_root,
                logs_dir=app.state.job_logs_dir,
            )
        except RuntimeError as exc:
            return _redirect_with_message(f"실행 거절: {exc}")

        return _redirect_with_message(f"no_data_trend queued ({job_id[:8]})")

    @app.post("/operations/regions/set-active")
    async def set_region_active(request: Request, _admin=Depends(_require_admin)):
        form = await _read_form_values(request)
        codes = _split_codes(form.get("codes"))
        mode = (form.get("mode") or "activate").strip().lower()

        if not codes:
            return _redirect_with_message("지역 코드가 비어 있습니다")

        is_active = mode == "activate"
        manager = RegionManager(app.state.db_path)
        result = manager.bulk_set_active_status(codes, is_active)

        if result.get("success"):
            return _redirect_with_message(
                f"regions {'activated' if is_active else 'deactivated'}: {result.get('affected_count', 0)}"
            )
        return _redirect_with_message(f"regions update failed: {result.get('error', 'unknown')}")

    return app


app = create_app()
