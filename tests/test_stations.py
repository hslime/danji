import csv
import importlib
from pathlib import Path

db_mod = importlib.import_module("src.db")
complexes_mod = importlib.import_module("src.complexes")
stations_mod = importlib.import_module("src.stations")

connect = db_mod.connect
init_schema = db_mod.init_schema
ComplexManager = complexes_mod.ComplexManager
import_stations_csv = stations_mod.import_stations_csv
rebuild_complex_nearest_station = stations_mod.rebuild_complex_nearest_station
get_station_status = stations_mod.get_station_status
normalize_line_name = stations_mod.normalize_line_name
build_open_seoul_rows = stations_mod._build_internal_station_rows_from_open_seoul_csv


def _write_stations_csv(path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["station_id", "station_name", "line_name", "latitude", "longitude"])
        writer.writeheader()
        writer.writerow(
            {
                "station_id": "st-1",
                "station_name": "강남역",
                "line_name": "2호선",
                "latitude": "37.497175",
                "longitude": "127.027926",
            }
        )
        writer.writerow(
            {
                "station_id": "st-2",
                "station_name": "역삼역",
                "line_name": "2호선",
                "latitude": "37.500622",
                "longitude": "127.036456",
            }
        )


def test_import_and_rebuild_nearest_station(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "stations.csv"
    _write_stations_csv(csv_path)

    ComplexManager(str(db_path))
    conn = connect(str(db_path))
    init_schema(conn)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO complexes (
            apt_seq, name, latitude, longitude, lawd_cd, umd_cd
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("apt-1", "테스트단지", 37.4980, 127.0300, "11680", "11680101"),
    )
    conn.commit()
    conn.close()

    imported = import_stations_csv(str(db_path), str(csv_path))
    assert imported["success"] is True
    assert imported["total"] == 2

    rebuilt = rebuild_complex_nearest_station(str(db_path))
    assert rebuilt["success"] is True
    assert rebuilt["processed"] == 1
    assert rebuilt["upserted"] == 1

    conn = connect(str(db_path))
    row = conn.execute(
        "SELECT station_name, distance_m FROM complex_nearest_station WHERE apt_seq = ?",
        ("apt-1",),
    ).fetchone()
    conn.close()

    assert row is not None
    assert row["station_name"] in {"강남역", "역삼역"}
    assert row["distance_m"] > 0


def test_station_status_counts(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "stations.csv"
    _write_stations_csv(csv_path)

    ComplexManager(str(db_path))
    conn = connect(str(db_path))
    init_schema(conn)
    conn.close()

    import_stations_csv(str(db_path), str(csv_path))
    status = get_station_status(str(db_path))

    assert status["success"] is True
    assert status["stations"] == 2
    assert status["mapped_complexes"] == 0


def test_normalize_line_name_for_common_codes():
    assert normalize_line_name("A05") == "공항철도"
    assert normalize_line_name("D10") == "신분당선"
    assert normalize_line_name("I128") == "인천1호선"
    assert normalize_line_name("I225") == "인천2호선"
    assert normalize_line_name("K220") == "수도권전철"
    assert normalize_line_name("941") == "우이신설선"
    assert normalize_line_name("699") == "김포골드라인"
    assert normalize_line_name("701") == "서해선"
    assert normalize_line_name("702") == "서해선"
    assert normalize_line_name("709") == "7호선"
    assert normalize_line_name("2호선") == "2호선"


def test_import_stations_csv_normalizes_line_name_codes(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "stations.csv"

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["station_id", "station_name", "line_name", "latitude", "longitude"])
        writer.writeheader()
        writer.writerow(
            {
                "station_id": "st-a",
                "station_name": "김포공항",
                "line_name": "A05",
                "latitude": "37.562434",
                "longitude": "126.801058",
            }
        )
        writer.writerow(
            {
                "station_id": "st-i",
                "station_name": "선학",
                "line_name": "I128",
                "latitude": "37.426684",
                "longitude": "126.698863",
            }
        )

    imported = import_stations_csv(str(db_path), str(csv_path), overwrite=True)
    assert imported["success"] is True

    conn = connect(str(db_path))
    rows = conn.execute("SELECT station_id, line_name FROM stations ORDER BY station_id").fetchall()
    conn.close()

    line_name_by_id = {row["station_id"]: row["line_name"] for row in rows}
    assert line_name_by_id["st-a"] == "공항철도"
    assert line_name_by_id["st-i"] == "인천1호선"


def test_build_open_seoul_rows_to_internal_format():
    csv_text = "\n".join(
        [
            "station_code,seoulmetro_code,external_code,station_name(kor),lat,lng",
            "1,221,221,역삼,37.500622,127.036456",
            "2,3128,I128,선학,37.426684,126.698863",
            "3,4307,D7,강남,37.497175,127.027926",
            "4,4814,701,원곡,37.3132037,126.7941208",
            "5,2711,709,장암,37.700109,127.053196",
        ]
    )
    built = build_open_seoul_rows(csv_text)

    assert built["read_count"] == 5
    assert built["skipped_count"] == 0
    assert len(built["rows"]) == 5
    assert built["rows"][0]["line_name"] == "2호선"
    assert built["rows"][1]["line_name"] == "인천1호선"
    assert built["rows"][2]["line_name"] == "신분당선"
    assert built["rows"][3]["line_name"] == "서해선"
    assert built["rows"][4]["line_name"] == "7호선"
