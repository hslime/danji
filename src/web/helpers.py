# -*- coding: utf-8 -*-
"""웹 라우트 공용 헬퍼 (순수 함수 + 폼/URL 유틸).

라우트 모듈들이 공유하는 입력 파싱·정규화 로직. FastAPI 나 app.state 에
의존하지 않는다(리다이렉트 헬퍼만 RedirectResponse 를 사용).
"""
from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlencode

from starlette.requests import Request
from starlette.responses import RedirectResponse


def _parse_int(raw_value: str | None, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(raw_value) if raw_value not in (None, "") else default
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def _parse_optional_int(raw_value: str | int | None, minimum: int | None = None, maximum: int | None = None) -> int | None:
    if raw_value is None:
        return None

    if isinstance(raw_value, int):
        value = raw_value
    else:
        text = str(raw_value).strip()
        if text == "":
            return None
        try:
            value = int(text)
        except ValueError:
            return None

    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _parse_optional_float(
    raw_value: Any,
    minimum: float | None = None,
    maximum: float | None = None,
) -> float | None:
    if raw_value in (None, ""):
        return None
    try:
        value = float(raw_value)
    except (TypeError, ValueError):
        return None

    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _split_codes(raw_value: str | None) -> list[str]:
    if not raw_value:
        return []
    normalized = raw_value.replace("\n", ",").replace(";", ",").replace(" ", ",")
    return [token.strip() for token in normalized.split(",") if token.strip()]


async def _read_form_values(request: Request) -> dict[str, str]:
    body = await request.body()
    parsed = parse_qs(body.decode("utf-8"), keep_blank_values=True)
    return {key: values[-1] for key, values in parsed.items()}


def _normalize_ids(raw_ids: list[str]) -> list[str]:
    deduped: list[str] = []
    for token in raw_ids:
        value = token.strip()
        if value and value not in deduped:
            deduped.append(value)
    return deduped


def _build_search_url(filters: dict[str, Any], offset: int) -> str:
    params: dict[str, Any] = {}
    for key, value in filters.items():
        if key == "offset":
            continue
        if value in (None, ""):
            continue
        if isinstance(value, bool):
            if value:
                params[key] = "true"
            continue
        params[key] = value
    params["offset"] = max(0, offset)
    return f"/search?{urlencode(params)}"


def redirect_with_message(message: str) -> RedirectResponse:
    """운영 콘솔로 돌아가며 결과 메시지를 쿼리로 전달(POST 후 리다이렉트)."""
    return RedirectResponse(url=f"/settings/operations?{urlencode({'msg': message})}", status_code=303)
