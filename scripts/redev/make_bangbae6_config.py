#!/usr/bin/env python3
"""Generate config JSON for bangbae6 (래미안원페를라)."""
import json, sys
sys.stdout.reconfigure(encoding='utf-8')

# ── alloc table rows (전용면적 열 없음 — 5-column 헤더 기준) ─────────────────
ALLOC_ROWS = """
          <tr>
            <td>소형 연립 (원룸·다가구 호실)</td>
            <td style="color:#fbbf24; font-weight:600;">5 ~ 12㎡</td>
            <td>1 ~ 3.4억</td>
            <td>1.1 ~ 3.7억</td>
            <td><span class="badge badge-red">59㎡도 추가분담금 필요</span></td>
          </tr>
          <tr>
            <td>중소형 연립 (투룸)</td>
            <td style="color:#fbbf24; font-weight:600;">12 ~ 25㎡</td>
            <td>2.4 ~ 7억</td>
            <td>2.6 ~ 7.7억</td>
            <td><span class="badge badge-yellow">59㎡ 배정 가능</span></td>
          </tr>
          <tr>
            <td>중형 연립 (쓰리룸)</td>
            <td style="color:#fbbf24; font-weight:600;">25 ~ 45㎡</td>
            <td>5 ~ 12.6억</td>
            <td>5.5 ~ 13.9억</td>
            <td><span class="badge badge-green">84㎡ 배정 가능</span></td>
          </tr>
          <tr>
            <td>대형 연립·단독다가구</td>
            <td style="color:#fbbf24; font-weight:600;">45㎡ 이상</td>
            <td>9억 이상</td>
            <td>9.9억 이상</td>
            <td><span class="badge badge-blue">84~106㎡ 자유 선택</span></td>
          </tr>
""".strip()

# ── investment cards ──────────────────────────────────────────────────────────
INVESTMENT_CARDS = """
    <div style="background:#161b2e; border:1px solid #1e2d4a; border-radius:12px; padding:20px;">
      <div style="font-size:13px; font-weight:700; color:#93c5fd; margin-bottom:10px;">재개발 조합원 자격</div>
      <div style="font-size:13px; color:#cbd5e1; line-height:1.9;">
        방배6구역은 <strong style="color:#e2e8f0;">연립다세대·단독다가구 밀집지역 재개발</strong>입니다. 조합원 권리가액의 핵심은 대지지분(㎡) × 공시지가이며, 공유 대지를 가진 연립은 지분 크기 편차가 큽니다.<br>
        <span style="color:#94a3b8;">• 조합원 자격: 관리처분인가일 이전 소유자</span><br>
        <span style="color:#94a3b8;">• 총 1,097세대 / 조합원 632 + 일반 465</span><br>
        <span style="color:#94a3b8;">• 일반분양: 분양가 상한제 적용 (서초구 투기과열지구)</span>
      </div>
    </div>

    <div style="background:#161b2e; border:1px solid #1e2d4a; border-radius:12px; padding:20px;">
      <div style="font-size:13px; font-weight:700; color:#93c5fd; margin-bottom:10px;">시세 영향 흐름 요약</div>
      <div style="font-size:13px; color:#cbd5e1; line-height:1.9;">
        <strong style="color:#e2e8f0;">정비구역 지정(2010) ~ 조합설립(2015)</strong>까지 방배6구역 인근 연립 시세 누적 상승. <strong style="color:#e2e8f0;">관리처분 인가(2017.12)</strong> 이후 거래 사실상 소멸.<br>
        <span style="color:#94a3b8;">• 단독 평균: 25.1억(2018) → 37.0억(2025) +47%</span><br>
        <span style="color:#94a3b8;">• 연립 투룸: 5.11억(2018) → 6.86억(2025) +34%</span><br>
        <span style="color:#94a3b8;">• 입주(2025.01) 후 주변 시세 재편 진행 중</span>
      </div>
    </div>

    <div style="background:#161b2e; border:1px solid #1e2d4a; border-radius:12px; padding:20px;">
      <div style="font-size:13px; font-weight:700; color:#93c5fd; margin-bottom:10px;">인근 부동산 투자 관점</div>
      <div style="font-size:13px; color:#cbd5e1; line-height:1.9;">
        입주 완료한 1,097세대 대단지는 <strong style="color:#e2e8f0;">방배동 생활 인프라·학군</strong>을 한 단계 업그레이드했습니다.<br>
        <span style="color:#94a3b8;">• 방배동 연립다세대: 입주 완료 후 신축 프리미엄 반영 중</span><br>
        <span style="color:#94a3b8;">• 4호선 이수역 도보권 가치 부각</span><br>
        <span style="color:#94a3b8;">• 방배5·7·13·14·15구역 등 후속 재건축 파급 효과 주목</span>
      </div>
    </div>
""".strip()

# ── impact detail cards ───────────────────────────────────────────────────────
IMPACT_DETAILS = """
    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">정비구역 지정 (2010)</div>
        <div class="idc-phase" style="background:#1e3a5f20; color:#60a5fa;">확정 공고</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up2">급등 ↑↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">6~12개월</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">투자 목적 외지인</span></div>
        <div class="idc-row"><span class="idc-key">방배6구역 추정 상승률</span><span class="idc-val" style="color:#ef4444;">+15~25%</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">재개발 확정으로 불확실성 제거</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">조합설립 인가 (2015.03)</div>
        <div class="idc-phase" style="background:#7c3aed20; color:#a78bfa;">조직 확정</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up2">급등 ↑↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">3~6개월 급등 후 안정</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">입주권 목적 매수</span></div>
        <div class="idc-row"><span class="idc-key">방배6구역 추정 상승률</span><span class="idc-val" style="color:#ef4444;">+20~35%</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">법적 조합원 자격 확정, 입주권 거래 시작</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">사업시행 인가 (2016.07)</div>
        <div class="idc-phase" style="background:#be123c20; color:#fb7185;">인허가</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up1">완만 상승 ↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">선반영 구간 (조합설립 후 이미 오름)</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">장기 보유 목적</span></div>
        <div class="idc-row"><span class="idc-key">방배6구역 추정 상승률</span><span class="idc-val" style="color:#f59e0b;">+5~15%</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">이미 조합설립 단계에서 선반영된 경우 많음</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">관리처분 인가 (2017.12)</div>
        <div class="idc-phase" style="background:#b4530920; color:#fbbf24;">이주 개시</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-wait">거래 중단 ⏸</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">이주 기간 전체 (~4년)</span></div>
        <div class="idc-row"><span class="idc-key">주요 현상</span><span class="idc-val">호가 급등 + 거래 실종</span></div>
        <div class="idc-row"><span class="idc-key">방배6구역 이주 기간</span><span class="idc-val" style="color:#fbbf24;">2018~2021년</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">매도 수요 없음, 이주로 인근 전세 급등</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">착공 (2022.08)</div>
        <div class="idc-phase" style="background:#d9770620; color:#fbbf24;">공사 시작</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-dn1">인근 약세 ↓</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">공사 기간 내내 (~2년)</span></div>
        <div class="idc-row"><span class="idc-key">주요 현상</span><span class="idc-val">소음·먼지로 인근 기피, 거래량↓</span></div>
        <div class="idc-row"><span class="idc-key">거래량 변화</span><span class="idc-val" style="color:#94a3b8;">317건(2016Q3) → 16건(2022Q4)</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">방배동 전체 연립 실거래 최저 구간</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">준공·입주 (2025.01)</div>
        <div class="idc-phase" style="background:#05692220; color:#34d399;">완성</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up2">주변 급등 ↑↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">신축 프리미엄 장기 유지</span></div>
        <div class="idc-row"><span class="idc-key">주요 현상</span><span class="idc-val">학군·생활 인프라 개선</span></div>
        <div class="idc-row"><span class="idc-key">방배동 2025 연립 투룸</span><span class="idc-val" style="color:#ef4444;">6.86억 (+34% vs 2018)</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">신축 단지 입주 후 주변 구축 동반 상승</span></div>
      </div>
    </div>
""".strip()

# ── config dict ───────────────────────────────────────────────────────────────
config = {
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

    "chart_area_label": "방배동 전체",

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
        {
            "time": "~2000년대 초",
            "time_color": "#475569",
            "tag": "시기 미상",
            "tag_class": "tag-unknown",
            "title": "주민 비공식 모임 결성",
            "body": "방배동 내 연립·다가구 노후화 심화로 일부 주민이 재건축 가능성을 자체 검토 시작."
        },
        {
            "time": "~2004~2005",
            "time_color": "#475569",
            "tag": "시기 추정",
            "tag_class": "tag-unknown",
            "title": "서울시 도시·주거환경정비 기본계획 반영 요청",
            "body": "서울시가 수립하는 10년 단위 기본계획에 해당 구역을 정비예정구역 후보로 포함시키기 위해 주민 또는 구청이 건의."
        },
        {
            "time": "~2005",
            "time_color": "#475569",
            "tag": "추정",
            "tag_class": "tag-approx",
            "title": "정비기본계획 공람 공고",
            "body": "서울시가 기본계획안을 30일 이상 공람 공고. 이 공람 공고 시점부터 호가 상승 시작."
        },
        {
            "time": "2006.03",
            "time_color": "#60a5fa",
            "tag": "차트 시작점",
            "tag_class": "tag-chart",
            "title": "정비예정구역 지정 (공식 확정)",
            "body": "서울특별시 고시로 방배6구역이 정비예정구역으로 공식 지정. MOLIT 실거래 API 제공 최초 시점(2006.01)과 일치하여 이 시점부터 가격 추이 추적 가능."
        }
    ],

    "event_flow": [
        {"date": "~2004~2005", "date_color": "#475569", "title": "기본계획\n공람 공고", "impact_class": "impact-flat", "impact_symbol": "↑", "reason": "소문 단계\n호가만 반응", "pre_data": True},
        {"date": "~2005", "date_color": "#475569", "title": "정비계획\n입안 공고", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "공식 공람\n기대감 상승", "pre_data": True},
        {"date": "2006.03", "date_color": "#60a5fa", "title": "정비예정구역\n지정", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "소문·기대감\n선반영 시작", "pre_data": False},
        {"date": "2010", "date_color": "#60a5fa", "title": "정비구역\n지정·고시", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "확정 공고\n실수요자 진입", "pre_data": False},
        {"date": "2015.03", "date_color": "#a78bfa", "title": "조합설립\n인가", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "법적 주체 확정\n투자 수요 급증", "pre_data": False},
        {"date": "2016.07", "date_color": "#fb7185", "title": "사업시행\n인가", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "인허가 완료\n사업 가시화", "pre_data": False},
        {"date": "2017.12", "date_color": "#fbbf24", "title": "관리처분\n인가", "impact_class": "impact-wait", "impact_symbol": "⏸", "reason": "이주 개시\n거래 사실상 중단", "pre_data": False},
        {"date": "2022.08", "date_color": "#fbbf24", "title": "착공", "impact_class": "impact-dn1", "impact_symbol": "↓", "reason": "인근 인프라 불편\n이주 수요 소멸", "pre_data": False},
        {"date": "2025.01", "date_color": "#34d399", "title": "준공·입주", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "신축 프리미엄\n주변 시세 재편", "pre_data": False}
    ],

    "villa_stats": [
        {"label": "원룸 평균가 (2018 → 2025)", "value": "2.93억 → 4.68억", "change": "▲ +60%", "change_color": "#34d399"},
        {"label": "투룸 평균가 (2018 → 2025)", "value": "5.11억 → 6.86억", "change": "▲ +34%", "change_color": "#34d399"},
        {"label": "거래량 최고 (2016Q3)", "value": "317건", "change": "관리처분 인가 직전 집중", "change_color": "#fbbf24"},
        {"label": "거래량 최저 (2022Q4)", "value": "16건", "change": "착공 직후 급감", "change_color": "#94a3b8"}
    ],

    "villa_notice": (
        "이 데이터는 방배동 전체 연립다세대 실거래 통계입니다. "
        "방배6구역 경계 외 거래도 포함되어 있으나, 방배동 전반의 재개발 기대감 흐름을 반영합니다. "
        "관리처분 인가(2017.12) 이후 이주 기간에는 거래 건수가 급감하여 일부 분기 데이터가 null 처리됩니다."
    ),

    "house_stats": [
        {"label": "2018년 평균가", "value": "25.1억원", "change": "연 109건 거래", "change_color": "#94a3b8"},
        {"label": "2021년 평균가", "value": "31.9억원", "change": "▲ 부동산 활황 최고점", "change_color": "#34d399"},
        {"label": "2025년 평균가", "value": "37.0억원", "change": "▲ +47% (vs 2018)", "change_color": "#34d399"},
        {"label": "2026년 평균가 (1~4월)", "value": "36.9억원", "change": "8건 (소수 거래)", "change_color": "#94a3b8"}
    ],

    "supply_stats": [
        {"label": "59㎡ (조합원 + 일반분양)", "value": "일반분양 분양가상한제 적용", "change": "추가분담금 0 ~ 3억 수준", "change_color": "#94a3b8"},
        {"label": "84㎡ (주력 평형)", "value": "조합원분양 분양가상한제 적용", "change": "추가분담금 0 ~ 5억 수준", "change_color": "#60a5fa"},
        {"label": "106㎡ (대형)", "value": "대형 분양가상한제 적용", "change": "추가분담금 0 ~ 7억 수준", "change_color": "#94a3b8"},
        {"label": "조합원 분양 / 일반 분양", "value": "632 / 465세대", "change": "일반 분양: 분양가상한제 적용", "change_color": "#94a3b8"}
    ],

    "alloc_table_rows_html": ALLOC_ROWS,
    "investment_cards_html": INVESTMENT_CARDS,
    "impact_details_html": IMPACT_DETAILS,

    "data_source_notice": (
        "국토교통부 실거래가 공개시스템 (MOLIT) API — 연립다세대·단독다가구 실거래 기반. "
        "분기별 거래 2건 미만은 null 처리. 방배동 전체 통계."
    ),

    "footer_text": "생성일: 2026-05-20 · 방배6구역(래미안원페를라) 재개발 분석"
}

out = "docs/templates/config_bangbae6.json"
with open(out, "w", encoding="utf-8") as f:
    json.dump(config, f, ensure_ascii=False, indent=2)

print(f"Written: {out}")
