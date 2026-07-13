# -*- coding: utf-8 -*-
"""데이터 갱신 job 실행 라우트 (POST /operations/*).

각 핸들러는 폼 값을 검증해 스크립트 실행 커맨드를 만들고 enqueue_job 으로
백그라운드 subprocess 를 띄운다. 실행 후 운영 콘솔로 리다이렉트한다.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, Depends
from starlette.requests import Request

from ...regions import RegionManager
from ..dependencies import require_admin
from ..helpers import _parse_int, _read_form_values, _split_codes, redirect_with_message
from ..job_service import enqueue_job

router = APIRouter()


@router.post("/operations/monthly-refresh")
async def run_monthly_refresh(request: Request, _admin=Depends(require_admin)):
    state = request.app.state
    form = await _read_form_values(request)
    months_backfill = _parse_int(form.get("months_backfill"), 3, 1, 24)
    num_of_rows = _parse_int(form.get("num_of_rows"), 1000, 10, 10000)
    raw_xml = form.get("raw_xml", "drop")
    raw_xml = raw_xml if raw_xml in {"keep", "drop"} else "drop"
    regions = _split_codes(form.get("regions"))
    skip_no_data = form.get("skip_no_data_trend") == "on"
    no_data_export = (form.get("no_data_export") or "").strip()

    command = [
        sys.executable,
        str(Path(state.project_root) / "scripts" / "monthly_refresh.py"),
        "--db-path",
        state.db_path,
        "--months-backfill",
        str(months_backfill),
        "--raw-xml",
        raw_xml,
        "--num-of-rows",
        str(num_of_rows),
    ]
    if regions:
        command += ["--regions", *regions]
    if skip_no_data:
        command.append("--skip-no-data-trend")
    if no_data_export:
        command += ["--no-data-export", no_data_export]

    try:
        job_id = enqueue_job(
            state.db_path,
            job_type="monthly_refresh",
            command=command,
            params={
                "months_backfill": months_backfill,
                "raw_xml": raw_xml,
                "regions": regions,
                "num_of_rows": num_of_rows,
                "skip_no_data_trend": skip_no_data,
                "no_data_export": no_data_export,
            },
            workdir=state.project_root,
            logs_dir=state.job_logs_dir,
        )
    except RuntimeError as exc:
        return redirect_with_message(f"실행 거절: {exc}")

    return redirect_with_message(f"monthly_refresh queued ({job_id[:8]})")


@router.post("/operations/villa-house-refresh")
async def run_villa_house_refresh(request: Request, _admin=Depends(require_admin)):
    state = request.app.state
    form = await _read_form_values(request)
    months_backfill = _parse_int(form.get("months_backfill"), 3, 1, 24)
    num_of_rows = _parse_int(form.get("num_of_rows"), 1000, 10, 10000)
    raw_xml = form.get("raw_xml", "drop")
    raw_xml = raw_xml if raw_xml in {"keep", "drop"} else "drop"
    regions = _split_codes(form.get("regions"))

    command = [
        sys.executable,
        str(Path(state.project_root) / "scripts" / "monthly_refresh_villa_house.py"),
        "--db-path",
        state.db_path,
        "--months-backfill",
        str(months_backfill),
        "--raw-xml",
        raw_xml,
        "--num-of-rows",
        str(num_of_rows),
    ]
    if regions:
        command += ["--regions", *regions]

    try:
        job_id = enqueue_job(
            state.db_path,
            job_type="villa_house_refresh",
            command=command,
            params={
                "months_backfill": months_backfill,
                "raw_xml": raw_xml,
                "regions": regions,
                "num_of_rows": num_of_rows,
            },
            workdir=state.project_root,
            logs_dir=state.job_logs_dir,
        )
    except RuntimeError as exc:
        return redirect_with_message(f"실행 거절: {exc}")

    return redirect_with_message(f"villa_house_refresh queued ({job_id[:8]})")


@router.post("/operations/rerun-incomplete")
async def run_rerun_incomplete(request: Request, _admin=Depends(require_admin)):
    state = request.app.state
    form = await _read_form_values(request)
    limit = _parse_int(form.get("limit"), 1000, 1, 10000)
    num_of_rows = _parse_int(form.get("num_of_rows"), 1000, 10, 10000)
    raw_xml = form.get("raw_xml", "drop")
    raw_xml = raw_xml if raw_xml in {"keep", "drop"} else "drop"
    lawd_cd = (form.get("lawd_cd") or "").strip()

    command = [
        sys.executable,
        str(Path(state.project_root) / "scripts" / "rerun_incomplete_months.py"),
        "--db-path",
        state.db_path,
        "--limit",
        str(limit),
        "--raw-xml",
        raw_xml,
        "--num-of-rows",
        str(num_of_rows),
    ]
    if lawd_cd:
        command += ["--lawd-cd", lawd_cd]

    try:
        job_id = enqueue_job(
            state.db_path,
            job_type="rerun_incomplete",
            command=command,
            params={
                "limit": limit,
                "raw_xml": raw_xml,
                "num_of_rows": num_of_rows,
                "lawd_cd": lawd_cd,
            },
            workdir=state.project_root,
            logs_dir=state.job_logs_dir,
        )
    except RuntimeError as exc:
        return redirect_with_message(f"실행 거절: {exc}")

    return redirect_with_message(f"rerun_incomplete queued ({job_id[:8]})")


@router.post("/operations/no-data-trend")
async def run_no_data_trend(request: Request, _admin=Depends(require_admin)):
    state = request.app.state
    form = await _read_form_values(request)
    start_yyyymm = (form.get("start_yyyymm") or "").strip()
    end_yyyymm = (form.get("end_yyyymm") or "").strip()
    months = _parse_int(form.get("months"), 3, 1, 24)
    export_path = (form.get("export_path") or "").strip()
    fail_on_inconsistency = form.get("fail_on_inconsistency") == "on"

    command = [
        sys.executable,
        str(Path(state.project_root) / "scripts" / "no_data_trend.py"),
        "--db-path",
        state.db_path,
    ]
    if start_yyyymm and end_yyyymm:
        command += ["--start-yyyymm", start_yyyymm, "--end-yyyymm", end_yyyymm]
    else:
        command += ["--months", str(months)]

    if export_path:
        command += ["--export", export_path]
    if fail_on_inconsistency:
        command.append("--fail-on-inconsistency")

    try:
        job_id = enqueue_job(
            state.db_path,
            job_type="no_data_trend",
            command=command,
            params={
                "start_yyyymm": start_yyyymm,
                "end_yyyymm": end_yyyymm,
                "months": months,
                "export_path": export_path,
                "fail_on_inconsistency": fail_on_inconsistency,
            },
            workdir=state.project_root,
            logs_dir=state.job_logs_dir,
        )
    except RuntimeError as exc:
        return redirect_with_message(f"실행 거절: {exc}")

    return redirect_with_message(f"no_data_trend queued ({job_id[:8]})")


@router.post("/operations/regions/set-active")
async def set_region_active(request: Request, _admin=Depends(require_admin)):
    form = await _read_form_values(request)
    codes = _split_codes(form.get("codes"))
    mode = (form.get("mode") or "activate").strip().lower()

    if not codes:
        return redirect_with_message("지역 코드가 비어 있습니다")

    is_active = mode == "activate"
    manager = RegionManager(request.app.state.db_path)
    result = manager.bulk_set_active_status(codes, is_active)

    if result.get("success"):
        return redirect_with_message(
            f"regions {'activated' if is_active else 'deactivated'}: {result.get('affected_count', 0)}"
        )
    return redirect_with_message(f"regions update failed: {result.get('error', 'unknown')}")
