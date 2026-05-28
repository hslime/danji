import sys
import time
import importlib
from pathlib import Path

import pytest

job_service = importlib.import_module("src.web.job_service")
enqueue_job = job_service.enqueue_job
get_job_run = job_service.get_job_run
list_job_runs = job_service.list_job_runs


def _wait_for_job(db_path: str, job_id: str, timeout_sec: float = 5.0):
    start = time.time()
    while time.time() - start < timeout_sec:
        row = get_job_run(db_path, job_id)
        if row and row["status"] in {"success", "failed"}:
            return row
        time.sleep(0.05)
    pytest.fail(f"job did not finish in time: {job_id}")


def test_enqueue_job_runs_and_writes_logs(tmp_path: Path):
    db_path = str(tmp_path / "apt.db")
    logs_dir = str(tmp_path / "jobs")

    job_id = enqueue_job(
        db_path,
        job_type="unit_job",
        command=[sys.executable, "-c", "print('hello-job')"],
        params={"k": "v"},
        workdir=str(tmp_path),
        logs_dir=logs_dir,
    )

    row = _wait_for_job(db_path, job_id)
    assert row["status"] == "success"
    assert row["exit_code"] == 0

    stdout_path = Path(row["stdout_path"])
    assert stdout_path.exists()
    assert "hello-job" in stdout_path.read_text(encoding="utf-8", errors="replace")

    jobs = list_job_runs(db_path, limit=10)
    assert any(job["job_id"] == job_id for job in jobs)


def test_single_flight_blocks_same_job_type(tmp_path: Path):
    db_path = str(tmp_path / "apt.db")
    logs_dir = str(tmp_path / "jobs")

    job_id = enqueue_job(
        db_path,
        job_type="monthly_refresh",
        command=[sys.executable, "-c", "import time; time.sleep(0.8); print('done')"],
        params={},
        workdir=str(tmp_path),
        logs_dir=logs_dir,
    )

    with pytest.raises(RuntimeError):
        enqueue_job(
            db_path,
            job_type="monthly_refresh",
            command=[sys.executable, "-c", "print('second')"],
            params={},
            workdir=str(tmp_path),
            logs_dir=logs_dir,
        )

    row = _wait_for_job(db_path, job_id)
    assert row["status"] == "success"
