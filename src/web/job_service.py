# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import sqlite3
import subprocess
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any


ACTIVE_STATUSES = {"queued", "running"}
_ENQUEUE_LOCK = threading.Lock()


def _connect(db_path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _now_str() -> str:
    return datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")


def ensure_job_runs_table(db_path: str) -> None:
    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS job_runs (
                job_id TEXT PRIMARY KEY,
                job_type TEXT NOT NULL,
                params_json TEXT,
                command_json TEXT,
                status TEXT NOT NULL,
                started_at TEXT,
                ended_at TEXT,
                exit_code INTEGER,
                stdout_path TEXT,
                stderr_path TEXT,
                error_msg TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_job_runs_type_status ON job_runs(job_type, status)"
        )
        cur.execute(
            "CREATE INDEX IF NOT EXISTS idx_job_runs_created_at ON job_runs(created_at DESC)"
        )
        conn.commit()
    finally:
        conn.close()


def has_active_job(db_path: str, job_type: str) -> bool:
    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM job_runs
            WHERE job_type = ?
              AND status IN ('queued', 'running')
            """,
            (job_type,),
        )
        row = cur.fetchone()
        return bool(row and row["cnt"] > 0)
    finally:
        conn.close()


def _update_job_state(
    db_path: str,
    job_id: str,
    *,
    status: str,
    started_at: str | None = None,
    ended_at: str | None = None,
    exit_code: int | None = None,
    error_msg: str | None = None,
) -> None:
    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            UPDATE job_runs
            SET status = ?,
                started_at = COALESCE(?, started_at),
                ended_at = COALESCE(?, ended_at),
                exit_code = COALESCE(?, exit_code),
                error_msg = COALESCE(?, error_msg)
            WHERE job_id = ?
            """,
            (status, started_at, ended_at, exit_code, error_msg, job_id),
        )
        conn.commit()
    finally:
        conn.close()


def _run_job_process(
    db_path: str,
    job_id: str,
    command: list[str],
    workdir: str,
    stdout_path: Path,
    stderr_path: Path,
) -> None:
    started_at = _now_str()
    _update_job_state(db_path, job_id, status="running", started_at=started_at)

    try:
        stdout_path.parent.mkdir(parents=True, exist_ok=True)
        with stdout_path.open("w", encoding="utf-8", errors="replace") as stdout_f, stderr_path.open(
            "w", encoding="utf-8", errors="replace"
        ) as stderr_f:
            proc = subprocess.Popen(
                command,
                cwd=workdir,
                stdout=stdout_f,
                stderr=stderr_f,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            exit_code = proc.wait()

        ended_at = _now_str()
        final_status = "success" if exit_code == 0 else "failed"
        _update_job_state(
            db_path,
            job_id,
            status=final_status,
            ended_at=ended_at,
            exit_code=exit_code,
        )
    except Exception as exc:
        ended_at = _now_str()
        _update_job_state(
            db_path,
            job_id,
            status="failed",
            ended_at=ended_at,
            error_msg=str(exc),
        )


def enqueue_job(
    db_path: str,
    *,
    job_type: str,
    command: list[str],
    params: dict[str, Any],
    workdir: str,
    logs_dir: str,
) -> str:
    ensure_job_runs_table(db_path)

    logs_root = Path(logs_dir).resolve()
    logs_root.mkdir(parents=True, exist_ok=True)

    with _ENQUEUE_LOCK:
        if has_active_job(db_path, job_type):
            raise RuntimeError(f"{job_type} is already running")

        job_id = uuid.uuid4().hex
        stdout_path = logs_root / f"{job_id}.stdout.log"
        stderr_path = logs_root / f"{job_id}.stderr.log"

        conn = _connect(db_path)
        try:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO job_runs (
                    job_id,
                    job_type,
                    params_json,
                    command_json,
                    status,
                    stdout_path,
                    stderr_path,
                    created_at
                )
                VALUES (?, ?, ?, ?, 'queued', ?, ?, ?)
                """,
                (
                    job_id,
                    job_type,
                    json.dumps(params, ensure_ascii=False),
                    json.dumps(command, ensure_ascii=False),
                    str(stdout_path),
                    str(stderr_path),
                    _now_str(),
                ),
            )
            conn.commit()
        finally:
            conn.close()

        thread = threading.Thread(
            target=_run_job_process,
            kwargs={
                "db_path": db_path,
                "job_id": job_id,
                "command": command,
                "workdir": workdir,
                "stdout_path": stdout_path,
                "stderr_path": stderr_path,
            },
            daemon=True,
        )
        thread.start()

        return job_id


def list_job_runs(db_path: str, limit: int = 50) -> list[dict[str, Any]]:
    ensure_job_runs_table(db_path)
    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                job_id,
                job_type,
                status,
                started_at,
                ended_at,
                exit_code,
                stdout_path,
                stderr_path,
                error_msg,
                created_at,
                params_json
            FROM job_runs
            ORDER BY created_at DESC, job_id DESC
            LIMIT ?
            """,
            (limit,),
        )
        rows = [dict(row) for row in cur.fetchall()]
        for row in rows:
            try:
                row["params"] = json.loads(row.get("params_json") or "{}")
            except json.JSONDecodeError:
                row["params"] = {}
        return rows
    finally:
        conn.close()


def get_job_run(db_path: str, job_id: str) -> dict[str, Any] | None:
    ensure_job_runs_table(db_path)
    conn = _connect(db_path)
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT
                job_id,
                job_type,
                status,
                started_at,
                ended_at,
                exit_code,
                stdout_path,
                stderr_path,
                error_msg,
                created_at,
                params_json,
                command_json
            FROM job_runs
            WHERE job_id = ?
            """,
            (job_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        payload = dict(row)
        for key in ("params_json", "command_json"):
            try:
                payload[key.replace("_json", "")] = json.loads(payload.get(key) or "{}")
            except json.JSONDecodeError:
                payload[key.replace("_json", "")] = {}
        return payload
    finally:
        conn.close()
