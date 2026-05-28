import importlib
import sys
from types import SimpleNamespace

cli = importlib.import_module("src.cli")


def _config():
    return {
        "api_key": "dummy-key",
        "base_url": "https://example.com/api",
        "default_lawd_cd": "11680",
        "default_start_yyyymm": "202501",
        "default_end_yyyymm": "202502",
        "default_raw_xml": "drop",
        "default_db_path": "data/test.db",
        "default_num_of_rows": 1000,
    }


def test_build_parser_parses_compare_command():
    parser = cli.build_parser(_config())
    args = parser.parse_args(["compare", "11680-1", "11680-2"])

    assert args.command == "compare"
    assert args.complex_ids == ["11680-1", "11680-2"]


def test_main_dispatches_ingest(monkeypatch):
    called = {}

    monkeypatch.setattr(cli, "load_config", lambda: _config())
    monkeypatch.setattr(cli, "setup_console_encoding", lambda: {"system": "test", "locale": "ko_KR", "encoding": "utf-8"})
    monkeypatch.setattr(cli.os, "makedirs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "connect", lambda db_path: "CONN")
    monkeypatch.setattr(cli, "init_schema", lambda conn: called.setdefault("init_schema_conn", conn))
    monkeypatch.setattr(
        cli,
        "ingest_range",
        lambda **kwargs: called.setdefault("ingest_kwargs", kwargs),
    )

    monkeypatch.setattr(sys, "argv", ["apt_analysis.py", "ingest", "--lawd-cd", "11680", "--start-yyyymm", "202501", "--end-yyyymm", "202501"])
    cli.main()

    assert called["init_schema_conn"] == "CONN"
    assert called["ingest_kwargs"]["conn"] == "CONN"
    assert called["ingest_kwargs"]["api_key"] == "dummy-key"
    assert called["ingest_kwargs"]["lawd_cd"] == "11680"
    assert called["ingest_kwargs"]["start_yyyymm"] == "202501"
    assert called["ingest_kwargs"]["end_yyyymm"] == "202501"


def test_main_dispatches_regions_handler_without_connect(monkeypatch):
    called = {}

    monkeypatch.setattr(cli, "load_config", lambda: _config())
    monkeypatch.setattr(cli, "setup_console_encoding", lambda: {"system": "test", "locale": "ko_KR", "encoding": "utf-8"})
    monkeypatch.setattr(cli.os, "makedirs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "connect", lambda db_path: (_ for _ in ()).throw(AssertionError("connect should not be called")))
    monkeypatch.setattr(cli, "init_schema", lambda conn: (_ for _ in ()).throw(AssertionError("init_schema should not be called")))
    monkeypatch.setattr(cli, "handle_regions_command", lambda args: called.setdefault("regions_cmd", args.regions_cmd))

    monkeypatch.setattr(sys, "argv", ["apt_analysis.py", "regions", "list"])
    cli.main()

    assert called["regions_cmd"] == "list"


def test_handle_regions_init_passes_overwrite_flag(monkeypatch):
    captured = {}

    monkeypatch.setattr(cli, "RegionManager", lambda db_path: object())

    def fake_init_region_data(db_path, csv_path, overwrite=False):
        captured["db_path"] = db_path
        captured["csv_path"] = csv_path
        captured["overwrite"] = overwrite
        return {"success": True, "imported_count": 0, "skipped_count": 0}

    monkeypatch.setattr(cli, "init_region_data", fake_init_region_data)

    args = SimpleNamespace(
        db_path="data/test.db",
        regions_cmd="init",
        csv_path="data/regions_code.csv",
        overwrite=True,
    )
    cli.handle_regions_command(args)

    assert captured["db_path"] == "data/test.db"
    assert captured["csv_path"] == "data/regions_code.csv"
    assert captured["overwrite"] is True


def test_main_dispatches_stations_handler_without_connect(monkeypatch):
    called = {}

    monkeypatch.setattr(cli, "load_config", lambda: _config())
    monkeypatch.setattr(cli, "setup_console_encoding", lambda: {"system": "test", "locale": "ko_KR", "encoding": "utf-8"})
    monkeypatch.setattr(cli.os, "makedirs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "connect", lambda db_path: (_ for _ in ()).throw(AssertionError("connect should not be called")))
    monkeypatch.setattr(cli, "init_schema", lambda conn: (_ for _ in ()).throw(AssertionError("init_schema should not be called")))
    monkeypatch.setattr(cli, "handle_stations_command", lambda args: called.setdefault("stations_cmd", args.stations_cmd))

    monkeypatch.setattr(sys, "argv", ["apt_analysis.py", "stations", "status"])
    cli.main()

    assert called["stations_cmd"] == "status"


def test_main_dispatches_schools_handler_without_connect(monkeypatch):
    called = {}

    monkeypatch.setattr(cli, "load_config", lambda: _config())
    monkeypatch.setattr(cli, "setup_console_encoding", lambda: {"system": "test", "locale": "ko_KR", "encoding": "utf-8"})
    monkeypatch.setattr(cli.os, "makedirs", lambda *args, **kwargs: None)
    monkeypatch.setattr(cli, "connect", lambda db_path: (_ for _ in ()).throw(AssertionError("connect should not be called")))
    monkeypatch.setattr(cli, "init_schema", lambda conn: (_ for _ in ()).throw(AssertionError("init_schema should not be called")))
    monkeypatch.setattr(cli, "handle_schools_command", lambda args: called.setdefault("schools_cmd", args.schools_cmd))

    monkeypatch.setattr(sys, "argv", ["apt_analysis.py", "schools", "status"])
    cli.main()

    assert called["schools_cmd"] == "status"
