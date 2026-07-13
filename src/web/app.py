# -*- coding: utf-8 -*-
"""FastAPI 앱 조립.

라우트 본체는 routes/ 하위 모듈(browse/api/settings/operations/legacy)로 분리돼
있고, 여기서는 설정값을 읽어 app.state 를 채운 뒤 라우터를 include 한다.
공용 로직: helpers.py(파싱/URL), dependencies.py(admin 인증).
"""
from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.templating import Jinja2Templates

from ..config import load_config
from .helpers import _parse_int, _parse_optional_float
from .job_service import ensure_job_runs_table
from .routes import api as api_routes
from .routes import browse as browse_routes
from .routes import legacy as legacy_routes
from .routes import operations as operations_routes
from .routes import settings as settings_routes

TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"

_DEFAULT_TILE_URL = "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
_DEFAULT_TILE_ATTRIBUTION = (
    '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap</a> contributors'
)


def _resolve_rooted_path(project_root: Path, raw_path: str) -> str:
    path = Path(raw_path)
    if not path.is_absolute():
        path = project_root / path
    return str(path.resolve())


def create_app():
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
    app.state.map_tile_url = (os.getenv("APT_WEB_MAP_TILE_URL", _DEFAULT_TILE_URL) or _DEFAULT_TILE_URL).strip()
    app.state.map_tile_attribution = (
        os.getenv("APT_WEB_MAP_TILE_ATTRIBUTION", _DEFAULT_TILE_ATTRIBUTION) or _DEFAULT_TILE_ATTRIBUTION
    ).strip()
    app.state.kakao_map_app_key = (os.getenv("APT_WEB_KAKAO_MAP_APP_KEY", "") or "").strip()
    app.state.map_default_lat = _parse_optional_float(os.getenv("APT_WEB_DEFAULT_LAT"), minimum=-90.0, maximum=90.0) or 37.4979
    app.state.map_default_lng = _parse_optional_float(os.getenv("APT_WEB_DEFAULT_LNG"), minimum=-180.0, maximum=180.0) or 127.0276
    app.state.admin_user = (os.getenv("APT_WEB_ADMIN_USER", "") or "").strip()
    app.state.admin_password = (os.getenv("APT_WEB_ADMIN_PASSWORD", "") or "").strip()
    app.state.templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    ensure_job_runs_table(app.state.db_path)

    app.include_router(browse_routes.router)
    app.include_router(api_routes.router)
    app.include_router(settings_routes.router)
    app.include_router(operations_routes.router)
    app.include_router(legacy_routes.router)

    return app


app = create_app()
