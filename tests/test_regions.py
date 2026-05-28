import csv
import importlib
from pathlib import Path

db_module = importlib.import_module("src.db")
regions_module = importlib.import_module("src.regions")

connect = db_module.connect
init_schema = db_module.init_schema
update_ingestion_status = db_module.update_ingestion_status
RegionManager = regions_module.RegionManager
init_region_data = regions_module.init_region_data


def _write_regions_csv(path: Path):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["lawd_cd", "region_name", "region_type", "parent_code"])
        writer.writeheader()
        writer.writerow({"lawd_cd": "11", "region_name": "서울특별시", "region_type": "CITY", "parent_code": ""})
        writer.writerow({"lawd_cd": "11680", "region_name": "서울 강남구", "region_type": "DISTRICT", "parent_code": "11"})
        writer.writerow({"lawd_cd": "11650", "region_name": "서울 서초구", "region_type": "DISTRICT", "parent_code": "11"})


def test_init_region_data_imports_and_activates_default(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "regions.csv"
    _write_regions_csv(csv_path)

    # ingestion_month_status 등 타 테이블도 함께 사용 가능한 상태로 초기화
    conn = connect(str(db_path))
    init_schema(conn)
    conn.close()

    result = init_region_data(str(db_path), str(csv_path))
    assert result["success"] is True
    assert result["imported_count"] == 3

    manager = RegionManager(str(db_path))
    active = manager.get_active_regions()
    active_codes = {r["lawd_cd"] for r in active}
    assert "11680" in active_codes


def test_init_region_data_overwrite_replaces_existing_rows(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "regions.csv"
    _write_regions_csv(csv_path)

    conn = connect(str(db_path))
    init_schema(conn)
    conn.close()

    first = init_region_data(str(db_path), str(csv_path))
    assert first["success"] is True

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["lawd_cd", "region_name", "region_type", "parent_code"])
        writer.writeheader()
        writer.writerow({"lawd_cd": "11", "region_name": "서울특별시", "region_type": "CITY", "parent_code": ""})
        writer.writerow({"lawd_cd": "11680", "region_name": "서울 강남구", "region_type": "DISTRICT", "parent_code": "11"})
        writer.writerow({"lawd_cd": "11710", "region_name": "서울 송파구", "region_type": "DISTRICT", "parent_code": "11"})

    second = init_region_data(str(db_path), str(csv_path), overwrite=True)
    assert second["success"] is True

    manager = RegionManager(str(db_path))
    codes = {r["lawd_cd"] for r in manager.get_all_regions()}
    assert "11710" in codes
    assert "11650" not in codes


def test_region_status_aggregates_ingestion_months(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "regions.csv"
    _write_regions_csv(csv_path)

    conn = connect(str(db_path))
    init_schema(conn)
    conn.close()

    manager = RegionManager(str(db_path))
    manager.import_regions_csv(str(csv_path))
    manager.bulk_set_active_status(["11680"], True)

    conn = connect(str(db_path))
    update_ingestion_status(conn, "11680", "202501", "success", 10, 10, 10)
    update_ingestion_status(conn, "11680", "202502", "partial", 10, 8, 10)
    conn.close()

    status = manager.get_data_status()
    gangnam = next(x for x in status if x["lawd_cd"] == "11680")

    assert gangnam["is_active"] == 1
    assert gangnam["collected_months"] == 2
    assert gangnam["success_count"] == 1
    assert gangnam["partial_count"] == 1
