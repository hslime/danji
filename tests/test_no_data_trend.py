from datetime import date

import pytest

from scripts.no_data_trend import build_no_data_summary, resolve_range
from src.db import connect, init_schema, update_ingestion_status


def test_resolve_range_uses_previous_month_when_missing_inputs():
    start_yyyymm, end_yyyymm = resolve_range(None, None, 3, today=date(2026, 2, 15))
    assert (start_yyyymm, end_yyyymm) == ("202511", "202601")


def test_resolve_range_rejects_partial_inputs():
    with pytest.raises(ValueError):
        resolve_range("202601", None, 3)


def test_build_no_data_summary_detects_sticky_and_inconsistency(tmp_path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)

    cur = conn.cursor()
    cur.executemany(
        "INSERT INTO regions (lawd_cd, region_name, region_type, is_active) VALUES (?, ?, 'DISTRICT', 1)",
        [
            ("11111", "alpha"),
            ("22222", "beta"),
        ],
    )

    update_ingestion_status(conn, "11111", "202601", "success", 0, 0, 0, status_reason="no_data")
    update_ingestion_status(conn, "11111", "202602", "success", 0, 0, 0, status_reason="no_data")
    update_ingestion_status(conn, "22222", "202601", "success", 0, 0, 0, status_reason="no_data")
    update_ingestion_status(conn, "22222", "202602", "success", 5, 5, 5, status_reason="full_match")

    cur.execute(
        "INSERT INTO transactions (lawd_cd, deal_ym, deal_date) VALUES (?, ?, ?)",
        ("22222", "202601", "2026-01-15"),
    )
    conn.commit()
    conn.close()

    summary = build_no_data_summary(str(db_path), "202601", "202602")

    assert summary["monthly_counts"] == [("202601", 2), ("202602", 1)]
    assert summary["total_no_data"] == 3
    assert summary["unique_no_data_regions"] == 2
    assert [row["lawd_cd"] for row in summary["sticky_regions"]] == ["11111"]
    assert summary["inconsistency_count"] == 1
    assert summary["all_zero_count"] == 3
