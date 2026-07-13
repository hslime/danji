# -*- coding: utf-8 -*-
"""웹 라우트 모듈 묶음.

각 모듈이 APIRouter(`router`)를 노출하고, app.create_app() 에서 include_router 로 조립한다.
- browse   : 탐색 HTML 페이지 (/map, /search, /finder, /compare, /apartments/{seq})
- api      : JSON API (/health, /api/*)
- settings : 운영/설정 HTML (/settings/*)
- operations: 데이터 갱신 job 실행 (POST /operations/*)
- legacy   : 구 경로 → /settings/* 리다이렉트
"""
