# danji

수도권(서울/경기/인천) 아파트·연립다세대·단독다가구 매매 실거래 데이터를 수집·분석하는 로컬 도구입니다.
국토교통부 MOLIT API로 데이터를 수집하고, SQLite에 저장 후 CLI와 로컬 웹 UI로 분석합니다.

## 주요 기능

- 실거래 데이터 수집 및 월별 집계 (아파트 / 연립다세대 / 단독다가구)
- 저평가 단지 탐색 및 이상치 탐지
- Leaflet.js 기반 로컬 지도 UI — 단지 위치·시세 표시
- 재개발·재건축 분석 HTML 페이지 자동 생성

## 기술 스택

Python 3.11+ · FastAPI · SQLite · Leaflet.js · matplotlib  
외부 API: [MOLIT 실거래](https://www.data.go.kr) · [Kakao](https://developers.kakao.com)

## 시작하기

### 1. 초기 설정 (필수)

> **클론 후 반드시 먼저 실행하세요.**

```bat
setup.bat
```

패키지 설치 → `.env` 생성 → 샘플 DB 복사 → 필요 폴더 생성을 자동으로 처리합니다.

### 2. API 키 발급

**MOLIT (필수)** — 아파트·연립다세대·단독다가구 실거래 수집, 키 하나로 모두 사용

1. [data.go.kr](https://www.data.go.kr) 로그인
2. `아파트매매 실거래상세 자료` 검색 (연립다세대, 단독다가구도 검색) → **활용신청**
3. 활용목적 입력 후 신청 (보통 즉시~1일 이내 승인)
4. 마이페이지 → 오픈API → 인증키 확인 후 `.env`에 입력

**Kakao REST (선택)** — 지오코딩(주소→좌표 변환)  
[developers.kakao.com](https://developers.kakao.com) → 앱 생성 → REST API 키

### 3. API 키 입력
`setup.bat` 실행 후 생성된 `.env` 파일을 열어 API 키를 입력합니다.

> `setup.bat`이 `.env` 생성과 샘플 DB(`apt_sample.db` → `apt.db`) 복사를 자동으로 처리합니다.

### 4. 참조 데이터 동기화 (선택)
역·학교 위치 데이터는 git에 기본값이 포함되어 있습니다. 새 노선 개통이나 학교 추가 시에만 갱신하면 됩니다.

| 파일 | 원천 | API 키 |
|------|------|--------|
| `data/stations_capital.csv` | 공개 GitHub URL | 불필요 |
| `data/schools_public.csv` | data.go.kr | MOLIT 키 필요 |

```bash
python scripts/sync_stations_capital.py
python scripts/sync_schools_public.py
```

### 5. 초기 데이터 수집
```bash
python apt_analysis.py regions init
python apt_analysis.py regions activate 11680   # 강남구
python apt_analysis.py batch-ingest
```

## 사용 방법

CLI 명령어를 직접 실행하거나, **Claude Code와 함께** 자연어로 작업할 수 있습니다.

### Claude Code 프롬프트 예시
```
# 데이터 수집·분석
"강남구 2025년 1월 데이터 수집해줘"
"저평가 단지 상위 10개 찾아줘"
"지난달 이상치 탐지 실행하고 결과 보여줘"
"월간 자동화 돌려줘"

# 재개발 분석
"반포주공1단지 재개발 분석 페이지 만들어줘"

# 참조 데이터 갱신
"지하철역 데이터 최신으로 갱신해줘"
"학교 데이터 동기화해줘"
```

### /apt 스킬 (재개발·재건축 분석)
Claude Code에서 `/apt` 슬래시 커맨드로 단지명을 입력하면 재개발·재건축 분석 HTML 페이지를 자동 생성합니다.

```
/apt 반포주공1단지
/apt 둔촌주공
```

타임라인, 단계별 시세 영향, 주변 연립·단독 가격 추이, 조합원 평형 배정 정보가 포함된 독립 실행 HTML 파일로 생성됩니다 (서버 불필요).

### 웹 UI 실행
```bash
# Windows
run_web.bat

# 직접 실행
python scripts/run_web.py --open-browser
# 브라우저에서 http://127.0.0.1:8000 접속
```

## 프로젝트 구조

```
danji/
├── apt_analysis.py       # CLI 진입점
├── src/                  # 핵심 모듈
│   └── web/              # FastAPI 웹 앱 (app.py=조립, routes/=라우터, helpers/dependencies)
├── scripts/              # 자동화 스크립트
│   └── redev/            # 재개발 분석 페이지 생성 파이프라인 (일회성)
├── tools/                # 디버깅·점검 도구
├── tests/                # 테스트
├── docs/templates/       # 재개발 페이지 템플릿
└── data/                 # CSV 데이터 및 DB
```

## 라이선스

MIT
