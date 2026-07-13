# -*- coding: utf-8 -*-
"""구 경로 → /settings/* 리다이렉트.

과거 최상위 경로(/dashboard, /reports 등)로 들어온 요청을 현재 /settings/*
구조로 307 리다이렉트한다(쿼리스트링 보존).
"""
from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.requests import Request

router = APIRouter()


def _redirect_legacy(request: Request, target_path: str) -> RedirectResponse:
    query = request.url.query
    url = target_path if not query else f"{target_path}?{query}"
    return RedirectResponse(url=url, status_code=307)


@router.get("/dashboard", response_class=HTMLResponse)
def dashboard_legacy(request: Request):
    return _redirect_legacy(request, "/settings")


@router.get("/ingestion-status", response_class=HTMLResponse)
def ingestion_status_legacy(request: Request):
    return _redirect_legacy(request, "/settings/ingestion-status")


@router.get("/reports", response_class=HTMLResponse)
def reports_legacy(request: Request):
    return _redirect_legacy(request, "/settings/reports")


@router.get("/reports/view/{file_name}", response_class=HTMLResponse)
def report_view_legacy(request: Request, file_name: str):
    return _redirect_legacy(request, f"/settings/reports/view/{file_name}")


@router.get("/reports/raw/{file_name}")
def report_raw_legacy(request: Request, file_name: str):
    return _redirect_legacy(request, f"/settings/reports/raw/{file_name}")


@router.get("/operations", response_class=HTMLResponse)
def operations_legacy(request: Request):
    return _redirect_legacy(request, "/settings/operations")


@router.get("/operations/jobs/{job_id}", response_class=HTMLResponse)
def operation_job_detail_legacy(request: Request, job_id: str):
    return _redirect_legacy(request, f"/settings/operations/jobs/{job_id}")
