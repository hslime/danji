import sqlite3
from pathlib import Path
import importlib

rerun_script = importlib.import_module("scripts.rerun_incomplete_months")

load_targets = rerun_script.load_targets
db_mod = importlib.import_module("src.db")
connect = db_mod.connect
init_schema = db_mod.init_schema
update_ingestion_status = db_mod.update_ingestion_status


def test_load_targets_excludes_dedup_only_partial(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)

    update_ingestion_status(conn, "11111", "202501", "failed", None, None, None)
    update_ingestion_status(conn, "22222", "202501", "partial", 10, 8, 7, status_reason="raw_items_shortfall")
    update_ingestion_status(conn, "33333", "202501", "partial", 10, 8, 10, status_reason="deduplicated_unique_conflict")
    update_ingestion_status(conn, "44444", "202501", "success", 10, 8, 10, status_reason="deduplicated_unique_conflict")
    update_ingestion_status(conn, "55555", "202501", "partial", 10, 8, None)
    conn.close()

    targets = load_targets(str(db_path), None, None)

    assert set(targets) == {
        ("11111", "202501"),
        ("22222", "202501"),
        ("55555", "202501"),
    }


def test_load_targets_applies_lawd_filter_and_limit(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)

    update_ingestion_status(conn, "11680", "202501", "partial", 10, 8, 7)
    update_ingestion_status(conn, "11680", "202502", "partial", 10, 8, 7)
    update_ingestion_status(conn, "11650", "202501", "partial", 10, 8, 7)
    conn.close()

    targets = load_targets(str(db_path), "11680", 1)

    assert targets == [("11680", "202501")]


def test_load_targets_fallback_when_raw_items_count_column_absent(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(str(db_path))
    cur = conn.cursor()
    cur.execute(
        """
        CREATE TABLE ingestion_month_status (
            lawd_cd TEXT NOT NULL,
            yyyymm TEXT NOT NULL,
            status TEXT NOT NULL,
            expected_total INTEGER,
            fetched_rows INTEGER,
            last_run_at TEXT,
            error_msg TEXT,
            PRIMARY KEY (lawd_cd, yyyymm)
        )
        """
    )
    cur.execute(
        "INSERT INTO ingestion_month_status (lawd_cd, yyyymm, status, expected_total, fetched_rows) VALUES (?, ?, ?, ?, ?)",
        ("11111", "202501", "failed", None, None),
    )
    cur.execute(
        "INSERT INTO ingestion_month_status (lawd_cd, yyyymm, status, expected_total, fetched_rows) VALUES (?, ?, ?, ?, ?)",
        ("22222", "202501", "partial", 10, 8),
    )
    cur.execute(
        "INSERT INTO ingestion_month_status (lawd_cd, yyyymm, status, expected_total, fetched_rows) VALUES (?, ?, ?, ?, ?)",
        ("33333", "202501", "partial", 10, 10),
    )
    conn.commit()
    conn.close()

    targets = load_targets(str(db_path), None, None)

    assert set(targets) == {("11111", "202501"), ("22222", "202501")}


def test_main_runs_stations_and_schools_rebuild_after_aggregate(monkeypatch):
    commands: list[list[str]] = []

    monkeypatch.setattr(rerun_script, "load_targets", lambda *args, **kwargs: [("11680", "202601")])
    monkeypatch.setattr(rerun_script, "run_command", lambda cmd: commands.append(cmd))
    monkeypatch.setattr(
        rerun_script.sys,
        "argv",
        [
            "rerun_incomplete_months.py",
            "--db-path",
            "data/apt.db",
            "--limit",
            "1",
        ],
    )

    rerun_script.main()

    assert len(commands) == 4
    assert commands[0][2] == "ingest"
    assert commands[1][2] == "aggregate"
    assert commands[2][2:4] == ["stations", "rebuild"]
    assert "--region-code" in commands[2]
    assert commands[3][2:4] == ["schools", "rebuild"]
    assert "--region-code" in commands[3]
