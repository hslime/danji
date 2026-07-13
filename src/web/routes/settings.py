# -*- coding: utf-8 -*-
"""설정/운영 HTML 라우트 (/settings/*).

대시보드, 수집 상태, 리포트 열람, 운영 콘솔(job 이력). 모두 require_admin
의존성으로 보호된다(관리자 자격 미설정 시 오픈).
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse
from starlette.requests import Request

from ..data_service import (
    detect_file_kind,
    get_dashboard_snapshot,
    list_report_files,
    query_ingestion_status,
    read_text_report,
    resolve_report_file,
)
from ..dependencies import require_admin
from ..job_service import get_job_run, list_job_runs

router = APIRouter()


@router.get("/settings", response_class=HTMLResponse)
def settings_home(request: Request, _admin=Depends(require_admin)):
    state = request.app.state
    snapshot = get_dashboard_snapshot(state.db_path)
    report_files = list_report_files(state.reports_dir, limit=12)
    return state.templates.TemplateResponse(request, "dashboard.html", {
        "request": request,
        "snapshot": snapshot,
        "report_files": report_files,
    })


@router.get("/settings/ingestion-status", response_class=HTMLResponse)
def settings_ingestion_status(
    request: Request,
    _admin=Depends(require_admin),
    start_yyyymm: str | None = Query(default=None),
    end_yyyymm: str | None = Query(default=None),
    status: str | None = Query(default=None),
    status_reason: str | None = Query(default=None),
    limit: int = Query(default=300, ge=1, le=5000),
):
    rows = query_ingestion_status(
        request.app.state.db_path,
        start_yyyymm=start_yyyymm,
        end_yyyymm=end_yyyymm,
        status=status,
        status_reason=status_reason,
        limit=limit,
    )
    return request.app.state.templates.TemplateResponse(request, "ingestion_status.html", {
        "request": request,
        "rows": rows,
        "filters": {
            "start_yyyymm": start_yyyymm or "",
            "end_yyyymm": end_yyyymm or "",
            "status": status or "",
            "status_reason": status_reason or "",
            "limit": limit,
        },
        "status_options": ["", "success", "partial", "failed"],
    })


@router.get("/settings/reports", response_class=HTMLResponse)
def settings_reports(request: Request, _admin=Depends(require_admin)):
    state = request.app.state
    files = list_report_files(state.reports_dir, limit=300)
    return state.templates.TemplateResponse(request, "reports.html", {
        "request": request,
        "files": files,
    })


@router.get("/settings/reports/view/{file_name}", response_class=HTMLResponse)
def settings_report_view(request: Request, file_name: str, _admin=Depends(require_admin)):
    state = request.app.state
    try:
        file_path = resolve_report_file(state.reports_dir, file_name)
    except (ValueError, FileNotFoundError):
        raise HTTPException(status_code=404, detail="report file not found")

    kind = detect_file_kind(file_name)
    if kind == "image":
        return state.templates.TemplateResponse(request, "report_view.html", {
            "request": request,
            "file_name": file_name,
            "kind": kind,
            "raw_path": f"/settings/reports/raw/{file_name}",
            "text_preview": "",
        })

    if kind == "text":
        text_preview = read_text_report(state.reports_dir, file_name)
        return state.templates.TemplateResponse(request, "report_view.html", {
            "request": request,
            "file_name": file_name,
            "kind": kind,
            "raw_path": f"/settings/reports/raw/{file_name}",
            "text_preview": text_preview,
        })

    return state.templates.TemplateResponse(request, "report_view.html", {
        "request": request,
        "file_name": file_name,
        "kind": "other",
        "raw_path": f"/settings/reports/raw/{file_name}",
        "text_preview": f"미리보기를 지원하지 않는 파일 형식입니다: {file_path.suffix}",
    })


@router.get("/settings/reports/raw/{file_name}")
def settings_report_raw(request: Request, file_name: str, _admin=Depends(require_admin)):
    try:
        file_path = resolve_report_file(request.app.state.reports_dir, file_name)
    except (ValueError, FileNotFoundError):
        raise HTTPException(status_code=404, detail="report file not found")
    return FileResponse(file_path)


@router.get("/settings/operations", response_class=HTMLResponse)
def settings_operations(request: Request, _admin=Depends(require_admin), msg: str = Query(default="")):
    jobs = list_job_runs(request.app.state.db_path, limit=100)
    return request.app.state.templates.TemplateResponse(request, "operations.html", {
        "request": request,
        "jobs": jobs,
        "msg": msg,
        "defaults": {
            "monthly_months_backfill": 3,
            "monthly_raw_xml": "drop",
            "monthly_num_of_rows": 1000,
            "vh_months_backfill": 3,
            "vh_raw_xml": "drop",
            "vh_num_of_rows": 1000,
            "rerun_limit": 1000,
            "rerun_raw_xml": "drop",
            "rerun_num_of_rows": 1000,
            "no_data_months": 3,
        },
    })


@router.get("/settings/operations/jobs/{job_id}", response_class=HTMLResponse)
def settings_operation_job_detail(request: Request, job_id: str, _admin=Depends(require_admin)):
    state = request.app.state
    job = get_job_run(state.db_path, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="job not found")

    logs_root = Path(state.job_logs_dir).resolve()

    def _read_preview(log_path: str | None) -> str:
        if not log_path:
            return ""
        resolved = Path(log_path).resolve()
        if resolved.parent != logs_root or not resolved.exists():
            return ""
        return resolved.read_text(encoding="utf-8", errors="replace")[:40000]

    stdout_preview = _read_preview(job.get("stdout_path"))
    stderr_preview = _read_preview(job.get("stderr_path"))

    return state.templates.TemplateResponse(request, "operation_job_detail.html", {
        "request": request,
        "job": job,
        "stdout_preview": stdout_preview,
        "stderr_preview": stderr_preview,
    })
