import os
from pathlib import Path

import pytest

from src.db import connect, init_schema, update_ingestion_status
from src.web.data_service import (
    get_dashboard_snapshot,
    list_report_files,
    query_ingestion_status,
    read_text_report,
    resolve_report_file,
)


def _seed_db(db_path: Path) -> None:
    conn = connect(str(db_path))
    init_schema(conn)
    cur = conn.cursor()
    cur.executemany(
        "INSERT INTO regions (lawd_cd, region_name, region_type, is_active) VALUES (?, ?, 'DISTRICT', 1)",
        [
            ("11111", "region-alpha"),
            ("22222", "region-beta"),
        ],
    )
    conn.commit()

    update_ingestion_status(conn, "11111", "202512", "partial", 10, 8, 7, status_reason="raw_items_shortfall")
    update_ingestion_status(conn, "11111", "202601", "success", 0, 0, 0, status_reason="no_data")
    update_ingestion_status(conn, "22222", "202601", "success", 12, 12, 12, status_reason="full_match")
    conn.close()


def test_dashboard_snapshot_aggregates_latest_month(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    _seed_db(db_path)

    snapshot = get_dashboard_snapshot(str(db_path), recent_months=6)

    assert snapshot["latest_yyyymm"] == "202601"
    assert snapshot["latest_counts"] == {"success": 2, "partial": 0, "failed": 0}
    assert snapshot["latest_total"] == 2
    assert snapshot["recent_status_rows"][0]["yyyymm"] == "202512"
    assert snapshot["recent_status_rows"][1]["yyyymm"] == "202601"


def test_query_ingestion_status_filters_by_reason(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    _seed_db(db_path)

    rows = query_ingestion_status(
        str(db_path),
        start_yyyymm="202601",
        end_yyyymm="202601",
        status="success",
        status_reason="no_data",
        limit=20,
    )

    assert len(rows) == 1
    assert rows[0]["lawd_cd"] == "11111"
    assert rows[0]["region_name"] == "region-alpha"


def test_report_file_listing_and_text_preview(tmp_path: Path):
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    txt_path = reports_dir / "sample_report.txt"
    png_path = reports_dir / "sample_chart.png"
    txt_path.write_text("hello\nworld\n", encoding="utf-8")
    png_path.write_bytes(b"\x89PNG\r\n\x1a\n")
    os.utime(txt_path, (txt_path.stat().st_atime + 2, txt_path.stat().st_mtime + 2))

    files = list_report_files(str(reports_dir), limit=10)
    assert files[0]["name"] == "sample_report.txt"
    assert {item["kind"] for item in files} == {"text", "image"}

    preview = read_text_report(str(reports_dir), "sample_report.txt")
    assert "hello" in preview


def test_resolve_report_file_blocks_parent_path(tmp_path: Path):
    reports_dir = tmp_path / "reports"
    reports_dir.mkdir(parents=True, exist_ok=True)

    with pytest.raises(ValueError):
        resolve_report_file(str(reports_dir), "../hack.txt")
