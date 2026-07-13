from pathlib import Path
import importlib
import sqlite3

monthly_refresh = importlib.import_module("scripts.monthly_refresh")


def _make_db(path):
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE regions (lawd_cd TEXT, is_active INTEGER)")
    conn.execute("CREATE TABLE ingestion_month_status (lawd_cd TEXT, yyyymm TEXT, status TEXT)")
    conn.executemany(
        "INSERT INTO regions (lawd_cd, is_active) VALUES (?, ?)",
        [("11680", 1), ("11740", 1), ("41000", 0)],  # 41000 비활성
    )
    conn.executemany(
        "INSERT INTO ingestion_month_status (lawd_cd, yyyymm, status) VALUES (?, ?, ?)",
        [
            ("11680", "202604", "success"), ("11680", "202605", "success"),
            ("11740", "202604", "success"),  # 11740은 202604까지만
            ("41000", "202606", "success"),  # 비활성 지역 (active 계산에서 제외되어야)
        ],
    )
    conn.commit()
    conn.close()


def test_earliest_needed_month_sql(tmp_path):
    """실제 SQL 경로(active/regions/이력없음)를 검증한다."""
    db = str(tmp_path / "t.db")
    _make_db(db)

    # active-only: 활성 지역(11680=202605, 11740=202604) 중 최소 → 202604 (비활성 41000 무시)
    assert monthly_refresh.earliest_needed_month(db) == "202604"
    # regions 필터: 11680만 → 202605
    assert monthly_refresh.earliest_needed_month(db, ["11680"]) == "202605"
    # 이력 없는 지역 → None
    assert monthly_refresh.earliest_needed_month(db, ["99999"]) is None


def _patch_common(monkeypatch, commands, earliest):
    monkeypatch.setattr(monthly_refresh, "run_command", lambda cmd: commands.append(cmd))
    monkeypatch.setattr(monthly_refresh, "previous_month", lambda _: "202601")
    monkeypatch.setattr(monthly_refresh, "earliest_needed_month", lambda *a, **k: earliest)


def _set_argv(monkeypatch, extra):
    monkeypatch.setattr(
        monthly_refresh.sys,
        "argv",
        ["monthly_refresh.py", "--db-path", "data/apt.db", "--months-backfill", "3", *extra],
    )


def test_up_to_date_no_coverage_phase(monkeypatch):
    """마지막 수집월이 신선도 창(202511~202601) 안이면 갭 메우기 단계는 생략된다."""
    commands: list[list[str]] = []
    _patch_common(monkeypatch, commands, earliest="202511")  # == freshness_start
    _set_argv(monkeypatch, [])

    monthly_refresh.main()

    # freshness ingest, aggregate, complexes init, stations, schools, no_data = 6
    assert len(commands) == 6
    ingest_cmd, aggregate_cmd, complexes_cmd, stations_cmd, schools_cmd, no_data_cmd = commands

    assert ingest_cmd[2] == "batch-ingest"
    assert "--overwrite" in ingest_cmd  # 신선도 창은 반드시 재수집
    assert ingest_cmd[ingest_cmd.index("--start-yyyymm") + 1] == "202511"
    assert ingest_cmd[ingest_cmd.index("--end-yyyymm") + 1] == "202601"

    assert aggregate_cmd[2] == "aggregate"
    assert aggregate_cmd[aggregate_cmd.index("--start-yyyymm") + 1] == "202511"

    assert complexes_cmd[2:4] == ["complexes", "init"]
    assert stations_cmd[2:4] == ["stations", "rebuild"]
    assert schools_cmd[2:4] == ["schools", "rebuild"]
    assert Path(no_data_cmd[1]).name == "no_data_trend.py"
    assert no_data_cmd[no_data_cmd.index("--start-yyyymm") + 1] == "202511"
    assert no_data_cmd[no_data_cmd.index("--end-yyyymm") + 1] == "202601"
    assert "--export" in no_data_cmd
    assert Path(no_data_cmd[-1]).name == "202601_no_data_trend.txt"


def test_gap_adds_coverage_phase(monkeypatch):
    """마지막 수집월이 신선도 창보다 과거면 skip 모드 갭 메우기 단계가 추가된다."""
    commands: list[list[str]] = []
    _patch_common(monkeypatch, commands, earliest="202508")  # < freshness_start(202511)
    _set_argv(monkeypatch, [])

    monthly_refresh.main()

    # coverage ingest, freshness ingest, aggregate, complexes init, stations, schools, no_data = 7
    assert len(commands) == 7
    coverage_cmd, freshness_cmd = commands[0], commands[1]

    assert coverage_cmd[2] == "batch-ingest"
    assert "--overwrite" not in coverage_cmd  # 갭 메우기는 skip 모드
    assert coverage_cmd[coverage_cmd.index("--start-yyyymm") + 1] == "202508"
    assert coverage_cmd[coverage_cmd.index("--end-yyyymm") + 1] == "202510"  # freshness_start - 1

    assert freshness_cmd[2] == "batch-ingest"
    assert "--overwrite" in freshness_cmd
    assert freshness_cmd[freshness_cmd.index("--start-yyyymm") + 1] == "202511"

    # 집계는 가장 이른 손댄 달(202508)부터
    aggregate_cmd = commands[2]
    assert aggregate_cmd[2] == "aggregate"
    assert aggregate_cmd[aggregate_cmd.index("--start-yyyymm") + 1] == "202508"


def test_max_months_caps_coverage(monkeypatch):
    """--max-months 는 갭 메우기 개월 수를 오래된 달부터 제한한다."""
    commands: list[list[str]] = []
    _patch_common(monkeypatch, commands, earliest="202501")  # 큰 갭
    _set_argv(monkeypatch, ["--max-months", "2"])

    monthly_refresh.main()

    coverage_cmd = commands[0]
    assert coverage_cmd[2] == "batch-ingest"
    assert coverage_cmd[coverage_cmd.index("--start-yyyymm") + 1] == "202501"
    # 202501 부터 2개월 → 202502 까지만
    assert coverage_cmd[coverage_cmd.index("--end-yyyymm") + 1] == "202502"


def test_skip_flags(monkeypatch):
    """--skip-complexes-init, --skip-no-data-trend 로 해당 단계를 생략한다."""
    commands: list[list[str]] = []
    _patch_common(monkeypatch, commands, earliest="202511")
    _set_argv(monkeypatch, ["--skip-complexes-init", "--skip-no-data-trend"])

    monthly_refresh.main()

    # freshness ingest, aggregate, stations, schools = 4
    assert len(commands) == 4
    assert commands[0][2] == "batch-ingest"
    assert commands[1][2] == "aggregate"
    assert commands[2][2:4] == ["stations", "rebuild"]
    assert commands[3][2:4] == ["schools", "rebuild"]
    assert not any(c[2:4] == ["complexes", "init"] for c in commands)
