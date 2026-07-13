# danji

## 진입점
- CLI: `apt_analysis.py` → `src/cli.py`
- 웹 서버: `scripts/run_web.py` → `src/web/app.py`
- DB 스키마: `src/db.py`

## 디렉터리 역할
- `src/` — 핵심 도메인 모듈 (db, ingest, complexes, schools, stations, stats…)
- `src/web/` — FastAPI 앱. `app.py`=설정+라우터 조립, `routes/`=영역별 라우터(browse/api/settings/operations/legacy), `helpers.py`=파싱/URL, `dependencies.py`=admin 인증, `data_service.py`=조회 로직, `job_service.py`=백그라운드 job
- `scripts/` — 실행형 자동화 스크립트 (수집/동기화/운영). `scripts/redev/`=재개발 분석 페이지 생성(일회성)
- `tools/` — 애드혹 디버깅·점검 스크립트 (하드코딩 값 포함, 일회성)
- `tests/` — `src/` 미러링

## 환경 변수 (.env)
| 변수 | 설명 |
|------|------|
| `MOLIT_API_KEY` | 국토부 실거래 API 키 (필수) |
| `KAKAO_API_KEY` | Kakao REST API 키 (지오코딩) |
| `APT_WEB_KAKAO_MAP_APP_KEY` | Kakao JS 키 (지도 표시, 선택) |
| `APT_WEB_MAP_PROVIDER` | `leaflet`(기본) 또는 `kakao` |
| `APT_WEB_ADMIN_USER` / `APT_WEB_ADMIN_PASSWORD` | 운영 엔드포인트 Basic Auth |
| `APT_WEB_DEFAULT_LAT` / `APT_WEB_DEFAULT_LNG` | 위치 권한 거부 시 fallback 좌표 |
| `DEFAULT_LAWD_CD` | 기본 지역 코드 (예: 11680=강남구) |
| `DEFAULT_DB_PATH` | DB 파일 경로 (기본: `data/apt.db`) |

## 참조 데이터 동기화
git에 기본값 포함. 새 노선/학교 추가 시에만 갱신.
- `stations_capital.csv` — 공개 URL, API 키 불필요: `python scripts/sync_stations_capital.py`
- `schools_public.csv` — data.go.kr, MOLIT 키 필요: `python scripts/sync_schools_public.py`

## 주의사항
- `data/apt.db` git 제외 (.gitignore)
- `.env` 절대 커밋 금지
- 지역코드(lawd_cd): 5자리, `data/regions_code.csv` 참고
- 지오코딩: `--api-type kakao|naver` 선택 가능
- 웹 실행 시 `--init-complexes-if-empty`로 단지 데이터 자동 초기화 가능
