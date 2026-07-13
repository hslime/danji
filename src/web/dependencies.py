# -*- coding: utf-8 -*-
"""공용 라우트 의존성.

admin Basic Auth 는 APT_WEB_ADMIN_USER / APT_WEB_ADMIN_PASSWORD 가 모두
설정된 경우에만 동작하고, 미설정 시에는 통과(오픈)한다. 자격 검증에 필요한
값은 request.app.state 에서 읽는다.
"""
from __future__ import annotations

import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBasic
from starlette.requests import Request

# auto_error=False: 자격 미제공이어도 401 을 자동 발생시키지 않고, 아래에서
# 인증 활성화 여부를 먼저 판단한다(미설정 시 오픈).
admin_security = HTTPBasic(auto_error=False)


def require_admin(request: Request, credentials=Depends(admin_security)):
    state = request.app.state
    admin_user = str(getattr(state, "admin_user", "") or "")
    admin_password = str(getattr(state, "admin_password", "") or "")

    if not (admin_user and admin_password):
        return

    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="admin auth required",
            headers={"WWW-Authenticate": "Basic"},
        )

    username = str(getattr(credentials, "username", "") or "")
    password = str(getattr(credentials, "password", "") or "")
    if not (
        secrets.compare_digest(username, admin_user)
        and secrets.compare_digest(password, admin_password)
    ):
        raise HTTPException(
            status_code=401,
            detail="invalid admin credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
