from pathlib import Path
import importlib

complexes_mod = importlib.import_module("src.complexes")
db_mod = importlib.import_module("src.db")
data_service_mod = importlib.import_module("src.web.data_service")

ComplexManager = complexes_mod.ComplexManager
connect = db_mod.connect
init_schema = db_mod.init_schema
find_custom_matches = data_service_mod.find_custom_matches
get_apartment_detail = data_service_mod.get_apartment_detail
get_compare_snapshot = data_service_mod.get_compare_snapshot
search_apartments = data_service_mod.search_apartments


def _seed_discovery_data(db_path: Path) -> None:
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
            ("apt-3", "Charlie Apt", "addr-3", "road-3", 1998, None, None, "11710", "11710101"),
        ],
    )

    tx_rows = [
        ("11680", "202601", "2026-01-10", 100000, 84.1, 10, "apt-1", "Alpha Apt", "11680", "11680101", "동A", 2005),
        ("11680", "202601", "2026-01-18", 102000, 84.1, 11, "apt-1", "Alpha Apt", "11680", "11680101", "동A", 2005),
        ("11680", "202601", "2026-01-08", 130000, 84.9, 15, "apt-2", "Bravo Apt", "11680", "11680102", "동B", 2012),
        ("11680", "202601", "2026-01-19", 132000, 84.9, 16, "apt-2", "Bravo Apt", "11680", "11680102", "동B", 2012),
        ("11710", "202601", "2026-01-20", 90000, 59.8, 7, "apt-3", "Charlie Apt", "11710", "11710101", "동C", 1998),
    ]

    cur.executemany(
        """
        INSERT INTO transactions (
            lawd_cd, deal_ym, deal_date, deal_amount, exclu_use_ar, floor,
            apt_seq, apt_nm, sgg_cd, umd_cd, umd_nm, build_year, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        tx_rows,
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
            ("apt-2", "202601", "B84", 2, 131000, 131000, 52000, 130000, 132000),
            ("apt-3", "202601", "B59", 1, 90000, 90000, 36000, 90000, 90000),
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


def test_search_apartments_filters_and_sorts(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    _seed_discovery_data(db_path)

    result = search_apartments(
        str(db_path),
        q="Apt",
        region_code="11680",
        min_tx_count=1,
        sort_by="tx_count",
        sort_order="desc",
        limit=10,
        offset=0,
    )

    assert result["not_ready"] is False
    assert result["total"] == 2
    assert result["items"][0]["apt_seq"] in {"apt-1", "apt-2"}
    assert result["items"][0].get("nearest_station_name") is not None
    assert result["items"][0].get("nearest_school_name") is not None


def test_get_apartment_detail_returns_stats(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    _seed_discovery_data(db_path)

    detail = get_apartment_detail(str(db_path), "apt-1")

    assert detail is not None
    assert detail["name"] == "Alpha Apt"
    assert detail["tx_count"] == 2
    assert len(detail["monthly_stats"]) >= 1
    assert len(detail["recent_transactions"]) >= 1
    assert detail["nearest_station"] is not None
    assert detail["nearest_station"]["station_name"] == "강남역"
    assert detail["nearest_school"] is not None
    assert detail["nearest_school"]["school_name"] == "역삼초"


def test_get_compare_snapshot_groups_by_area(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    _seed_discovery_data(db_path)

    snapshot = get_compare_snapshot(str(db_path), ["apt-1", "apt-2"], yyyymm="202601")

    assert snapshot["error"] is None
    assert snapshot["target_yyyymm"] == "202601"
    assert len(snapshot["complexes"]) == 2
    assert "84㎡ 이상 102㎡ 미만" in snapshot["rows_by_area"]


def test_find_custom_matches_uses_undervalued_logic(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    _seed_discovery_data(db_path)

    rows = find_custom_matches(
        str(db_path),
        area_bucket="B84",
        region_type="sgg",
        region_code="11680",
        percentile=100,
        months=1,
        min_transactions=1,
        limit=10,
    )

    assert len(rows) >= 2
    assert rows[0]["area_bucket"] == "B84"
    assert "nearest_station_name" in rows[0]
    assert "nearest_school_name" in rows[0]


def test_find_custom_matches_applies_station_weighted_scoring(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "apt.db"
    ComplexManager(str(db_path))

    conn = connect(str(db_path))
    init_schema(conn)
    cur = conn.cursor()
    cur.executemany(
        """
        INSERT INTO complexes (apt_seq, name, latitude, longitude, lawd_cd, umd_cd)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            ("apt-1", "Alpha Apt", 37.50, 127.02, "11680", "11680101"),
            ("apt-2", "Bravo Apt", 37.49, 127.01, "11680", "11680102"),
        ],
    )
    cur.executemany(
        """
        INSERT INTO complex_nearest_station (
            apt_seq, station_id, station_name, line_name, distance_m, station_latitude, station_longitude
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        [
            ("apt-1", "st-1", "강남역", "2호선", 200.0, 37.497175, 127.027926),
            ("apt-2", "st-2", "역삼역", "2호선", 1800.0, 37.500622, 127.036456),
        ],
    )
    conn.commit()
    conn.close()

    def fake_undervalued(**kwargs):
        return [
            {
                "apt_seq": "apt-1",
                "apt_nm": "Alpha Apt",
                "umd_nm": "동A",
                "area_bucket": "B84",
                "build_year": 2005,
                "avg_price_per_py": 50000,
                "total_tx_count": 2,
                "percentile_rank": 15.0,
            },
            {
                "apt_seq": "apt-2",
                "apt_nm": "Bravo Apt",
                "umd_nm": "동B",
                "area_bucket": "B84",
                "build_year": 2012,
                "avg_price_per_py": 50000,
                "total_tx_count": 2,
                "percentile_rank": 5.0,
            },
        ]

    monkeypatch.setattr(data_service_mod, "find_undervalued_complexes", fake_undervalued)

    rows = find_custom_matches(str(db_path), limit=10)

    assert rows[0]["apt_seq"] == "apt-1"
    assert rows[0]["finder_score"] > rows[1]["finder_score"]
    assert rows[0]["finder_station_bonus"] > rows[1]["finder_station_bonus"]
    assert rows[0]["finder_school_bonus"] >= rows[1]["finder_school_bonus"]


def test_find_custom_matches_deduplicates_same_apt_seq(tmp_path: Path, monkeypatch):
    db_path = tmp_path / "apt.db"
    ComplexManager(str(db_path))

    conn = connect(str(db_path))
    init_schema(conn)
    conn.close()

    def fake_undervalued(**kwargs):
        return [
            {
                "apt_seq": "apt-1",
                "apt_nm": "Alpha Apt",
                "umd_nm": "동A",
                "area_bucket": "B84",
                "build_year": 2005,
                "avg_price_per_py": 51000,
                "total_tx_count": 2,
                "percentile_rank": 20.0,
            },
            {
                "apt_seq": "apt-1",
                "apt_nm": "Alpha Apt",
                "umd_nm": "동A",
                "area_bucket": "B59",
                "build_year": 2005,
                "avg_price_per_py": 49000,
                "total_tx_count": 3,
                "percentile_rank": 8.0,
            },
            {
                "apt_seq": "apt-2",
                "apt_nm": "Bravo Apt",
                "umd_nm": "동B",
                "area_bucket": "B84",
                "build_year": 2012,
                "avg_price_per_py": 53000,
                "total_tx_count": 2,
                "percentile_rank": 10.0,
            },
        ]

    monkeypatch.setattr(data_service_mod, "find_undervalued_complexes", fake_undervalued)

    rows = find_custom_matches(str(db_path), limit=10)

    assert len(rows) == 2
    assert rows[0]["apt_seq"] == "apt-1"
    assert rows[0]["area_bucket"] == "B59"
    assert rows[0]["match_count"] == 2
    assert set(rows[0]["matched_area_buckets"]) == {"B84", "B59"}


def test_search_apartments_filters_by_map_bounds(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    _seed_discovery_data(db_path)

    result = search_apartments(
        str(db_path),
        min_lat=37.495,
        max_lat=37.505,
        min_lng=127.015,
        max_lng=127.03,
        has_coords_only=True,
        limit=20,
        offset=0,
    )

    assert result["total"] >= 1
    assert any(row["apt_seq"] == "apt-1" for row in result["items"])
    assert all(row["latitude"] is not None and row["longitude"] is not None for row in result["items"])
