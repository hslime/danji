from pathlib import Path
import importlib

monthly_refresh = importlib.import_module("scripts.monthly_refresh")


def test_main_runs_no_data_trend_by_default(monkeypatch):
    commands: list[list[str]] = []

    monkeypatch.setattr(monthly_refresh, "run_command", lambda cmd: commands.append(cmd))
    monkeypatch.setattr(monthly_refresh, "previous_month", lambda _: "202601")
    monkeypatch.setattr(
        monthly_refresh.sys,
        "argv",
        [
            "monthly_refresh.py",
            "--db-path",
            "data/apt.db",
            "--months-backfill",
            "3",
        ],
    )

    monthly_refresh.main()

    assert len(commands) == 5

    ingest_cmd, aggregate_cmd, stations_cmd, schools_cmd, no_data_cmd = commands
    assert ingest_cmd[2] == "batch-ingest"
    assert aggregate_cmd[2] == "aggregate"
    assert stations_cmd[2:4] == ["stations", "rebuild"]
    assert schools_cmd[2:4] == ["schools", "rebuild"]
    assert Path(no_data_cmd[1]).name == "no_data_trend.py"
    assert no_data_cmd[2:8] == [
        "--db-path",
        "data/apt.db",
        "--start-yyyymm",
        "202511",
        "--end-yyyymm",
        "202601",
    ]
    assert no_data_cmd[-2] == "--export"
    assert Path(no_data_cmd[-1]).name == "202601_no_data_trend.txt"


def test_main_skips_no_data_trend_when_flag_set(monkeypatch):
    commands: list[list[str]] = []

    monkeypatch.setattr(monthly_refresh, "run_command", lambda cmd: commands.append(cmd))
    monkeypatch.setattr(monthly_refresh, "previous_month", lambda _: "202601")
    monkeypatch.setattr(
        monthly_refresh.sys,
        "argv",
        [
            "monthly_refresh.py",
            "--db-path",
            "data/apt.db",
            "--months-backfill",
            "3",
            "--skip-no-data-trend",
        ],
    )

    monthly_refresh.main()

    assert len(commands) == 4
    assert commands[0][2] == "batch-ingest"
    assert commands[1][2] == "aggregate"
    assert commands[2][2:4] == ["stations", "rebuild"]
    assert commands[3][2:4] == ["schools", "rebuild"]
