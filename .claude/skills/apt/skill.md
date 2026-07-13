---
name: apt
description: 아파트명을 입력하면 재개발·재건축 분석 HTML 페이지를 자동 생성합니다. 타임라인, 단계별 시세 영향, 연립다세대/단독다가구 가격 추이 차트, 조합원 평형 배정 정보를 포함합니다.
argument-hint: "[아파트명]"
allowed-tools: Bash(python *), WebSearch, WebFetch
---

# /apt — 재개발·재건축 분석 페이지 생성

**Invocation:** `/apt [아파트명]`  
**Example:** `/apt 디에이치방배`

---

## Purpose

Given an apartment name, generate a standalone HTML analysis page showing:
- Pre-designation history and timeline
- Per-stage price impact (event flow cards)
- Villa / house quarterly price trend charts (from local DB)
- Allotment table (조합원 평형 배정) with 대지지분 correction

The output is saved to `docs/[zone_slug]_redevelopment.html`.

---

## Step-by-step Workflow

### Step 1 — Gather Apartment Metadata (web search)

Search for:
- Full address (시/구/동)
- 구역명 (정비구역 이름, e.g. "방배6구역")
- 재건축 vs 재개발 여부
- 총 세대수, 시공사, 착공일, 입주일
- 공급 평형 (59㎡/84㎡/106㎡ etc.)
- 조합원 분양 세대수 vs 일반 분양 세대수

Store these in a `config` dict (see Config Schema below).

### Step 2 — Gather Timeline Events (web search)

Search for "[구역명] 정비사업 타임라인" or "[구역명] 재건축 일지":

Find dates for as many of these milestones as possible:
- 정비예정구역 지정
- 정비구역 지정
- 추진위원회 구성 (optional)
- 조합설립 인가
- 사업시행 인가
- 관리처분 인가
- 이주·철거 기간
- 착공
- 준공·입주

Also search for pre-designation events (~구역 기본계획 공람, 주민 동의 활동 등) — record approximate dates or note if unknown.

Store timeline events in `config["timeline_events"]` and pre-steps in `config["pre_steps"]`.

### Step 3 — Extract sgg_cd and umd_nm

Look up the administrative code in the DB using the dedicated lookup script:
```bash
python scripts/lookup_db.py --db data/apt.db --umd 동명
```
Replace `동명` with the 동 name from Step 1 (e.g. `방배동`, `반포동`).

Store `config["sgg_cd"]` and `config["umd_nm"]`.

### Step 4 — Generate Chart Data

Run the data generation script:
```bash
python scripts/redev/gen_redev_data.py \
  --sgg_cd SGGCD \
  --umd_nm UMD_NM \
  --db data/apt.db \
  --out docs/templates/_chart_data_ZONE.js \
  --start_ym 200601
```

This outputs a JS file with QUARTERS, VILLA_*, HOUSE_* arrays.

**Zone filtering (optional but recommended):** When the zone covers a specific 지번 range, add `--bonbun_min` / `--bonbun_max` to limit villa data to that range. This gives more accurate price signals than using 동 전체 data.

```bash
python scripts/redev/gen_redev_data.py \
  --sgg_cd SGGCD \
  --umd_nm UMD_NM \
  --db data/apt.db \
  --out docs/templates/_chart_data_ZONE.js \
  --start_ym 200601 \
  --bonbun_min 880 --bonbun_max 1060
```

- `jibun` field format: `"946-8"` → bonbun=946, bubun=8
- Villa filter uses exact bonbun integer extraction via SQL
- House filter uses first-digit LIKE matching (privacy-masked data: `"9**"`)
- Store the range in config as `"chart_area_label": "방배5구역 인근 (880~1060번지)"` — this label appears in the chart section headings

Read the generated JS file to get the data.

### Step 5 — Compute Event Indices

For each timeline event date (YYYY.MM format), compute the QUARTERS array index:
```
Quarter index = (year - start_year) * 4 + (quarter - 1)
where quarter = ceil(month / 3)
```

For example, if QUARTERS starts at 2006Q1 (index 0):
- 2010Q2 → index 17
- 2015Q1 → index 36

Store as `config["event_indices"]` dict (e.g. `{"예정구역": 0, "정비구역": 17, ...}`).

### Step 6 — Render the Template

```bash
python scripts/redev/gen_redev_page.py \
  --config /path/to/config.json \
  --data docs/templates/_chart_data_ZONE.js \
  --template docs/templates/redev_template.html \
  --out docs/ZONE_redevelopment.html
```

Alternatively, Claude can directly fill in the `%%PLACEHOLDER%%` markers in the template by reading `docs/templates/redev_template.html` and writing the output file.

### Step 7 — Verify Output

Open the generated HTML in a browser (or check for obvious issues):
- Check that chart data JS has correct QUARTERS length
- Check that IDX_* values match the timeline dates
- Check that hero meta stats are correct
- Confirm all %%PLACEHOLDER%% markers are gone from the output

Report the output file path to the user.

---

## Config Schema

```json
{
  "apt_name": "래미안원페를라",
  "zone_name": "방배6구역",
  "zone_type": "재개발",
  "location": "서울 서초구 방배동",
  "umd_nm": "방배동",
  "sgg_cd": "11650",
  "data_range": "2006.01 ~ 2026.04",
  "total_units": "1,097세대",
  "scale": "16개동 / 최고 22층",
  "move_in_date": "2025.01",
  "builder": "삼성물산",
  "supply_sizes": ["59㎡", "84㎡", "106㎡"],
  "member_units": 632,
  "general_units": 465,
  "approx_gongsi_price": "200~280만원/㎡",
  "management_date": "2017.12",
  "chart_area_label": "방배6구역 인근 (730~810번지)",
  "event_indices": {
    "예정구역": 0,
    "정비구역": 17,
    "조합설립": 36,
    "사업시행": 42,
    "관리처분": 47,
    "착공": 66,
    "입주": 76
  },
  "timeline_events": [
    {"date": "2006.03", "label": "정비예정구역\n지정", "desc": "최초 정비 대상\n구역으로 선정", "color_class": "gray"},
    {"date": "2010", "label": "정비구역\n지정", "desc": "방배6구역\n63,197㎡", "color_class": "blue"},
    {"date": "2015.03", "label": "조합설립\n인가", "desc": "주민 동의율\n충족 후 설립", "color_class": "purple"},
    {"date": "2016.07", "label": "사업시행\n인가", "desc": "서울시\n사업계획 승인", "color_class": "red"},
    {"date": "2017.12", "label": "관리처분\n인가", "desc": "이주·철거\n본격 시작", "color_class": "yellow"},
    {"date": "2018~2021", "label": "이주·철거\n진행", "desc": "기존 연립·다가구\n전면 철거", "color_class": "yellow2"},
    {"date": "2022.08", "label": "착공", "desc": "삼성물산\n공사 시작", "color_class": "orange"},
    {"date": "2025.01", "label": "준공·입주", "desc": "래미안원페를라\n1,097세대", "color_class": "green"}
  ],
  "pre_steps": [
    {"time": "~2000년대 초", "time_color": "#475569", "tag": "시기 미상", "tag_class": "tag-unknown", "title": "주민 비공식 모임 결성", "body": "방배동 내 연립·다가구 노후화 심화로 일부 주민이 재건축 가능성을 자체 검토 시작."},
    {"time": "~2004~2005", "time_color": "#475569", "tag": "시기 추정", "tag_class": "tag-unknown", "title": "서울시 도시·주거환경정비 기본계획 반영 요청", "body": "서울시가 수립하는 10년 단위 기본계획에 해당 구역을 정비예정구역 후보로 포함시키기 위해 주민 또는 구청이 건의."},
    {"time": "~2005", "time_color": "#475569", "tag": "추정", "tag_class": "tag-approx", "title": "정비기본계획 공람 공고", "body": "서울시가 기본계획안을 30일 이상 공람 공고. 이 공람 공고 시점부터 호가 상승 시작."},
    {"time": "2006.03", "time_color": "#60a5fa", "tag": "차트 시작점", "tag_class": "tag-chart", "title": "정비예정구역 지정 (공식 확정)", "body": "서울특별시 고시로 방배6구역이 정비예정구역으로 공식 지정. MOLIT 실거래 API 제공 최초 시점(2006.01)과 일치하여 이 시점부터 가격 추이 추적 가능."}
  ],
  "event_flow": [
    {"date": "~2004~2005", "date_color": "#475569", "title": "기본계획\n공람 공고", "impact_class": "impact-flat", "impact_symbol": "↑", "reason": "소문 단계\n호가만 반응", "pre_data": true},
    {"date": "~2005", "date_color": "#475569", "title": "정비계획\n입안 공고", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "공식 공람\n기대감 상승", "pre_data": true},
    {"date": "2006.03", "date_color": "#60a5fa", "title": "정비예정구역\n지정", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "소문·기대감\n선반영 시작", "pre_data": false},
    {"date": "2010", "date_color": "#60a5fa", "title": "정비구역\n지정·고시", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "확정 공고\n실수요자 진입", "pre_data": false},
    {"date": "2015.03", "date_color": "#a78bfa", "title": "조합설립\n인가", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "법적 주체 확정\n투자 수요 급증", "pre_data": false},
    {"date": "2016.07", "date_color": "#fb7185", "title": "사업시행\n인가", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "인허가 완료\n사업 가시화", "pre_data": false},
    {"date": "2017.12", "date_color": "#fbbf24", "title": "관리처분\n인가", "impact_class": "impact-wait", "impact_symbol": "⏸", "reason": "이주 개시\n거래 사실상 중단", "pre_data": false},
    {"date": "2022.08", "date_color": "#fbbf24", "title": "착공", "impact_class": "impact-dn1", "impact_symbol": "↓", "reason": "인근 인프라 불편\n이주 수요 소멸", "pre_data": false},
    {"date": "2025.01", "date_color": "#34d399", "title": "준공·입주", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "신축 프리미엄\n주변 시세 재편", "pre_data": false}
  ]
}
```

---

## Placeholder Reference

The template (`docs/templates/redev_template.html`) uses these `%%...%%` markers:

| Placeholder | Content |
|---|---|
| `%%PAGE_TITLE%%` | `<title>` 텍스트 |
| `%%HERO_LOCATION_TAG%%` | 히어로 위치 태그 |
| `%%APT_NAME%%` | 아파트 이름 |
| `%%ZONE_FULL_LABEL%%` | 구역명 + 재건축/재개발 |
| `%%DATA_RANGE%%` | 차트 데이터 범위 |
| `%%META_TOTAL_UNITS%%` | 총 세대수 |
| `%%META_APT_NAME_LAB%%` | 총 규모 레이블 |
| `%%META_SCALE%%` | 단지 규모 |
| `%%META_MOVE_IN%%` | 입주 시작 연월 |
| `%%META_BUILDER%%` | 시공사 |
| `%%ZONE_NAME%%` | 구역명만 |
| `%%PRE_STEPS_HTML%%` | pre-step 블록들 |
| `%%TIMELINE_ITEMS_HTML%%` | tl-item 블록들 |
| `%%TIMELINE_NOTICE_BODY%%` | 타임라인 안내 텍스트 |
| `%%EVENT_FLOW_HTML%%` | ef-card 블록들 |
| `%%IMPACT_DETAILS_HTML%%` | impact-detail-card 블록들 |
| `%%UMD_NM%%` | 읍면동명 |
| `%%CHART_AREA_LABEL%%` | 차트 섹션 제목용 지역 레이블 (기본값: `{umd_nm} 전체`) |
| `%%EVENT_LEGEND_HTML%%` | 이벤트 범례 블록들 |
| `%%VILLA_STATS_HTML%%` | 연립다세대 주요 수치 |
| `%%VILLA_NOTICE%%` | 연립다세대 차트 해석 주의사항 |
| `%%HOUSE_STATS_HTML%%` | 단독다가구 주요 수치 |
| `%%INVESTMENT_CARDS_HTML%%` | 재건축 투자 관점 카드들 |
| `%%DATA_SOURCE_NOTICE%%` | 데이터 출처 안내 |
| `%%ALLOC_ZONE_NAME%%` | 평형 배정 섹션의 구역명 |
| `%%ALLOC_TABLE_ROWS%%` | alloc table tr 블록들 |
| `%%SUPPLY_STATS_HTML%%` | 공급 평형 stat-box들 |
| `%%FOOTER_TEXT%%` | 페이지 하단 생성 정보 |
| `%%CHART_DATA_JS%%` | QUARTERS, VILLA_*, HOUSE_*, IDX_* JS 상수 블록 |

---

## Key Business Rules

- **데이터 시작점**: MOLIT villa API는 2006년부터 제공 — 차트도 2006Q1부터 시작
- **면적 구분**: 원룸(<33㎡), 투룸(33~60㎡), 쓰리룸(60~85㎡), 대형(85㎡+)
- **거래 2건 미만 분기**: null 처리 (Chart.js spanGaps:true로 연결)
- **대지지분**: 노후 재건축에서 감정평가액 ≈ 대지지분(㎡) × 공시지가 (전용면적 아님)
- **재건축 vs 재개발**: 안전진단 필요 여부 다름. 방배6구역은 단독·다가구 밀집→재개발
- **IDX 계산**: QUARTERS 배열 인덱스 기준 — 착공/입주 인덱스가 색상 구분과 수직선 위치 결정
- **IDX 미정의 → null 선언**: `event_indices`에 없는 키(e.g. `예정구역` 없는 경우)는 `null`로 자동 선언됨 — `ReferenceError` 방지
- **구역 필터**: `bonbun_min/max`로 필터링 시 `chart_area_label`에 범위 명시; house 데이터는 privacy-masked이므로 first-digit LIKE 매칭만 가능
- **alloc 테이블 헤더**: 5-column (종전 보유 유형 / 대지지분 / 추정 감정평가액 / 추정 권리가액 / 배정 평형) — 전용면적 열 없음
