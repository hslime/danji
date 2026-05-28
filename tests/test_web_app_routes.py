import importlib
from pathlib import Path

from fastapi.routing import APIRoute
from fastapi.testclient import TestClient

complexes_mod = importlib.import_module("src.complexes")
db_mod = importlib.import_module("src.db")

ComplexManager = complexes_mod.ComplexManager
connect = db_mod.connect
init_schema = db_mod.init_schema


def _build_seeded_client(tmp_path: Path, monkeypatch) -> TestClient:
    db_path = tmp_path / "apt.db"
    ComplexManager(str(db_path))

    conn = connect(str(db_path))
    init_schema(conn)
    cur = conn.cursor()

    cur.executemany(
        """
        INSERT INTO complexes (
            apt_seq, name, address, road_address, build_year, latitude, longitude, lawd_cd, umd_cd
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("apt-1", "Alpha Apt", "addr-1", "road-1", 2005, 37.50, 127.02, "11680", "11680101"),
            ("apt-2", "Bravo Apt", "addr-2", "road-2", 2012, 37.49, 127.01, "11680", "11680102"),
        ],
    )

    cur.executemany(
        """
        INSERT INTO transactions (
            lawd_cd, deal_ym, deal_date, deal_amount, exclu_use_ar, floor,
            apt_seq, apt_nm, sgg_cd, umd_cd, umd_nm, build_year, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        [
            ("11680", "202601", "2026-01-10", 100000, 84.1, 10, "apt-1", "Alpha Apt", "11680", "11680101", "동A", 2005),
            ("11680", "202601", "2026-01-18", 102000, 84.1, 11, "apt-1", "Alpha Apt", "11680", "11680101", "동A", 2005),
            ("11680", "202601", "2026-01-19", 132000, 84.9, 16, "apt-2", "Bravo Apt", "11680", "11680102", "동B", 2012),
        ],
    )

    cur.executemany(
        """
        INSERT INTO complex_monthly_stats (
            apt_seq, yyyymm, area_bucket, tx_count, avg_price, median_price,
            price_per_py, min_price, max_price
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("apt-1", "202601", "B84", 2, 101000, 101000, 40000, 100000, 102000),
            ("apt-2", "202601", "B84", 1, 132000, 132000, 52000, 132000, 132000),
        ],
    )

    cur.executemany(
        """
        INSERT INTO complex_nearest_station (
            apt_seq, station_id, station_name, line_name, distance_m, station_latitude, station_longitude
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("apt-1", "st-1", "강남역", "2호선", 320.0, 37.497175, 127.027926),
            ("apt-2", "st-2", "역삼역", "2호선", 540.0, 37.500622, 127.036456),
        ],
    )

    cur.executemany(
        """
        INSERT INTO complex_nearest_school (
            apt_seq, school_id, school_name, school_level, student_count, class_count,
            distance_m, school_latitude, school_longitude
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("apt-1", "sch-1", "역삼초", "초등학교", 420, 18, 280.0, 37.4955, 127.0330),
            ("apt-2", "sch-2", "역삼중", "중학교", 610, 24, 710.0, 37.4990, 127.0400),
        ],
    )

    conn.commit()
    conn.close()

    reports_dir = tmp_path / "reports"
    jobs_dir = tmp_path / "jobs"
    reports_dir.mkdir(parents=True, exist_ok=True)
    jobs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("MOLIT_API_KEY", "dummy")
    monkeypatch.setenv("APT_WEB_DB_PATH", str(db_path))
    monkeypatch.setenv("APT_WEB_REPORTS_DIR", str(reports_dir))
    monkeypatch.setenv("APT_WEB_JOB_LOGS_DIR", str(jobs_dir))

    app_module = importlib.import_module("src.web.app")
    app = app_module.create_app()
    return TestClient(app)


def _build_empty_client(tmp_path: Path, monkeypatch) -> TestClient:
    db_path = tmp_path / "apt-empty.db"

    conn = connect(str(db_path))
    init_schema(conn)
    conn.close()

    reports_dir = tmp_path / "reports-empty"
    jobs_dir = tmp_path / "jobs-empty"
    reports_dir.mkdir(parents=True, exist_ok=True)
    jobs_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("MOLIT_API_KEY", "dummy")
    monkeypatch.setenv("APT_WEB_DB_PATH", str(db_path))
    monkeypatch.setenv("APT_WEB_REPORTS_DIR", str(reports_dir))
    monkeypatch.setenv("APT_WEB_JOB_LOGS_DIR", str(jobs_dir))

    app_module = importlib.import_module("src.web.app")
    app = app_module.create_app()
    return TestClient(app)


def test_request_not_registered_as_query_param(tmp_path: Path, monkeypatch):
    _build_seeded_client(tmp_path, monkeypatch)
    app_module = importlib.import_module("src.web.app")
    app = app_module.create_app()

    for route in app.routes:
        if isinstance(route, APIRoute):
            query_param_names = [param.name for param in route.dependant.query_params]
            assert "request" not in query_param_names


def test_root_redirects_to_map(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.get("/", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers.get("location") == "/map"


def test_discovery_pages_render(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    map_page = client.get("/map")
    search = client.get("/search?q=Alpha")
    finder = client.get(
        "/finder?area_bucket=B84&region_type=sgg&region_code=11680&percentile=100&months=1&min_transactions=1"
    )
    compare = client.get("/compare?apt_seq=apt-1&apt_seq=apt-2&yyyymm=202601")
    detail = client.get("/apartments/apt-1")

    assert map_page.status_code == 200
    assert "지도 탐색(빠른 탐색)" in map_page.text
    assert "이 지역 다시 검색" in map_page.text

    assert search.status_code == 200
    assert "아파트 검색" in search.text
    assert "Alpha Apt" in search.text
    assert "강남역" in search.text
    assert "역삼초" in search.text

    assert finder.status_code == 200
    assert "조건별 맞춤 찾기" in finder.text
    assert "최근접 학교" in finder.text

    assert compare.status_code == 200
    assert "선택 단지 요약" in compare.text

    assert detail.status_code == 200
    assert "Alpha Apt" in detail.text
    assert "위치 지도" in detail.text
    assert 'data-map-provider="leaflet"' in detail.text


def test_detail_map_kakao_falls_back_without_key(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("APT_WEB_MAP_PROVIDER", "kakao")
    client = _build_seeded_client(tmp_path, monkeypatch)

    detail = client.get("/apartments/apt-1")

    assert detail.status_code == 200
    assert 'data-map-provider="leaflet"' in detail.text
    assert "Leaflet으로 표시했습니다" in detail.text


def test_discovery_api_endpoints_return_payload(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    apartments = client.get("/api/apartments?q=Apt&region_code=11680&limit=10")
    detail = client.get("/api/apartments/apt-1")
    compare = client.get("/api/compare?apt_seq=apt-1&apt_seq=apt-2&yyyymm=202601")
    finder = client.get(
        "/api/finder?area_bucket=B84&region_type=sgg&region_code=11680&percentile=100&months=1&min_transactions=1&limit=10"
    )

    assert apartments.status_code == 200
    apartments_json = apartments.json()
    assert apartments_json["total"] >= 2
    assert any(row["apt_seq"] == "apt-1" for row in apartments_json["items"])
    assert any(row.get("nearest_station_name") == "강남역" for row in apartments_json["items"])

    assert detail.status_code == 200
    assert detail.json()["apt_seq"] == "apt-1"
    assert detail.json()["nearest_station"]["station_name"] == "강남역"
    assert detail.json()["nearest_school"]["school_name"] == "역삼초"

    assert compare.status_code == 200
    assert compare.json()["error"] is None
    assert len(compare.json()["complexes"]) == 2

    assert finder.status_code == 200
    assert finder.json()["count"] >= 1
    assert any(row.get("nearest_school_name") == "역삼초" for row in finder.json()["items"])


def test_api_apartments_supports_map_bounds(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.get(
        "/api/apartments?min_lat=37.495&max_lat=37.505&min_lng=127.015&max_lng=127.03&limit=30"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 1
    assert all(row["latitude"] is not None and row["longitude"] is not None for row in payload["items"])
    assert any(row["apt_seq"] == "apt-1" for row in payload["items"])


def test_settings_routes_and_legacy_redirects(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    settings_home = client.get("/settings")
    settings_ingestion = client.get("/settings/ingestion-status")
    settings_reports = client.get("/settings/reports")
    settings_ops = client.get("/settings/operations")

    legacy_dashboard = client.get("/dashboard", follow_redirects=False)
    legacy_ingestion = client.get("/ingestion-status", follow_redirects=False)
    legacy_reports = client.get("/reports", follow_redirects=False)
    legacy_ops = client.get("/operations", follow_redirects=False)

    assert settings_home.status_code == 200
    assert settings_ingestion.status_code == 200
    assert settings_reports.status_code == 200
    assert settings_ops.status_code == 200

    assert legacy_dashboard.status_code == 307
    assert legacy_dashboard.headers.get("location") == "/settings"
    assert legacy_ingestion.status_code == 307
    assert legacy_ingestion.headers.get("location") == "/settings/ingestion-status"
    assert legacy_reports.status_code == 307
    assert legacy_reports.headers.get("location") == "/settings/reports"
    assert legacy_ops.status_code == 307
    assert legacy_ops.headers.get("location") == "/settings/operations"


def test_settings_requires_basic_auth_when_configured(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("APT_WEB_ADMIN_USER", "admin")
    monkeypatch.setenv("APT_WEB_ADMIN_PASSWORD", "secret")
    client = _build_seeded_client(tmp_path, monkeypatch)

    unauthorized = client.get("/settings")
    authorized = client.get("/settings", auth=("admin", "secret"))

    assert unauthorized.status_code == 401
    assert unauthorized.headers.get("www-authenticate") == "Basic"
    assert authorized.status_code == 200


def test_operations_post_requires_basic_auth_when_configured(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("APT_WEB_ADMIN_USER", "admin")
    monkeypatch.setenv("APT_WEB_ADMIN_PASSWORD", "secret")
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.post("/operations/regions/set-active", data={"codes": "11680", "mode": "activate"})

    assert response.status_code == 401
    assert response.headers.get("www-authenticate") == "Basic"


def test_search_accepts_empty_numeric_query_values(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.get(
        "/search?region_code=11680&build_year_min=&build_year_max=&min_avg_deal_amount=&max_avg_deal_amount=&min_price_per_py=&max_price_per_py="
    )

    assert response.status_code == 200
    assert "아파트 검색" in response.text


def test_finder_accepts_empty_numeric_query_values(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.get(
        "/finder?region_code=11680&age_min=&age_max=&percentile=&months=&min_transactions=&limit="
    )

    assert response.status_code == 200
    assert "조건별 맞춤 찾기" in response.text


def test_search_uses_default_region_when_no_query(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.get("/search")

    assert response.status_code == 200
    assert 'value="11680"' in response.text
    assert "검색 대기 상태" in response.text
    assert "검색 결과 (총" not in response.text


def test_search_initial_load_shows_not_ready_when_complexes_missing(tmp_path: Path, monkeypatch):
    client = _build_empty_client(tmp_path, monkeypatch)

    response = client.get("/search")

    assert response.status_code == 200
    assert "단지 데이터 미초기화" in response.text


def test_api_search_accepts_empty_numeric_query_values(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.get(
        "/api/apartments?region_code=11680&build_year_min=&build_year_max=&min_avg_deal_amount=&max_avg_deal_amount=&min_price_per_py=&max_price_per_py="
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] >= 1


def test_api_finder_accepts_empty_numeric_query_values(tmp_path: Path, monkeypatch):
    client = _build_seeded_client(tmp_path, monkeypatch)

    response = client.get(
        "/api/finder?region_code=11680&age_min=&age_max=&percentile=&months=&min_transactions=&limit="
    )

    assert response.status_code == 200
    payload = response.json()
    assert "count" in payload
