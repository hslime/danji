#!/usr/bin/env python3
"""Generate config JSON for bangbae5 (디에이치방배)."""
import json, sys
sys.stdout.reconfigure(encoding='utf-8')

# ── alloc table rows ──────────────────────────────────────────────────────────
ALLOC_ROWS = """
          <tr>
            <td>소형 단독주택</td>
            <td style="color:#fbbf24; font-weight:600;">60㎡ 이하</td>
            <td>2.4 ~ 3.6억</td>
            <td>2.5 ~ 3.8억</td>
            <td><span class="badge badge-red">59㎡ (추가분담금 상당)</span></td>
          </tr>
          <tr>
            <td>중소형 단독주택</td>
            <td style="color:#fbbf24; font-weight:600;">60 ~ 100㎡</td>
            <td>3.6 ~ 6억</td>
            <td>3.8 ~ 6.3억</td>
            <td><span class="badge badge-yellow">59㎡ 또는 84㎡</span></td>
          </tr>
          <tr>
            <td>중형 단독주택</td>
            <td style="color:#fbbf24; font-weight:600;">100 ~ 160㎡</td>
            <td>6 ~ 9.6억</td>
            <td>6.3 ~ 10.1억</td>
            <td><span class="badge badge-green">84㎡ 또는 101㎡</span></td>
          </tr>
          <tr>
            <td>대형 단독주택</td>
            <td style="color:#fbbf24; font-weight:600;">160 ~ 260㎡</td>
            <td>9.6 ~ 15.6억</td>
            <td>10.1 ~ 16.4억</td>
            <td><span class="badge badge-blue">101㎡ 또는 114㎡</span></td>
          </tr>
          <tr>
            <td>특대형 단독주택</td>
            <td style="color:#fbbf24; font-weight:600;">260㎡ 이상</td>
            <td>15.6억 이상</td>
            <td>16.4억 이상</td>
            <td><span class="badge badge-blue">114㎡ · 143㎡ · 펜트하우스</span></td>
          </tr>
""".strip()

# ── investment cards ──────────────────────────────────────────────────────────
INVESTMENT_CARDS = """
    <div style="background:#161b2e; border:1px solid #1e2d4a; border-radius:12px; padding:20px;">
      <div style="font-size:13px; font-weight:700; color:#93c5fd; margin-bottom:10px;">단독주택 재건축의 특이점</div>
      <div style="font-size:13px; color:#cbd5e1; line-height:1.9;">
        방배5구역은 <strong style="color:#e2e8f0;">단독주택 밀집지역 주택재건축</strong>입니다. 조합원 권리가액의 핵심은 개별 대지면적 전체이므로 연립다세대 재개발보다 지분 크기 편차가 작습니다.<br>
        <span style="color:#94a3b8;">• 조합원 자격: 사업지 내 단독주택·토지 소유자</span><br>
        <span style="color:#94a3b8;">• 대지지분: 개별 부지 100% (공유 없음)</span><br>
        <span style="color:#94a3b8;">• 비례율: 대규모(3,064세대) 사업으로 안정적 예상</span>
      </div>
    </div>

    <div style="background:#161b2e; border:1px solid #1e2d4a; border-radius:12px; padding:20px;">
      <div style="font-size:13px; font-weight:700; color:#93c5fd; margin-bottom:10px;">시세 영향 흐름 요약</div>
      <div style="font-size:13px; color:#cbd5e1; line-height:1.9;">
        <strong style="color:#e2e8f0;">정비구역 지정(2010)</strong> 이후 방배동 단독 시세가 꾸준히 상승. <strong style="color:#e2e8f0;">관리처분 인가(2016)</strong> 전후로 거래가 사실상 멈추고, 이주·철거 기간(2016~2022) 인근 연립다세대도 영향을 받았습니다.<br>
        <span style="color:#94a3b8;">• 단독 평균: 17.5억(2016) → 43.0억(2025) +146%</span><br>
        <span style="color:#94a3b8;">• 연립 투룸: 3.83억(2016) → 7.49억(2026) +95%</span><br>
        <span style="color:#94a3b8;">• 입주(2026.09) 후 주변 시세 재편 예상</span>
      </div>
    </div>

    <div style="background:#161b2e; border:1px solid #1e2d4a; border-radius:12px; padding:20px;">
      <div style="font-size:13px; font-weight:700; color:#93c5fd; margin-bottom:10px;">인근 부동산 투자 관점</div>
      <div style="font-size:13px; color:#cbd5e1; line-height:1.9;">
        입주를 앞둔 3,064세대 대단지는 <strong style="color:#e2e8f0;">방배동 전체 인프라(상업·교통·학군)</strong>를 한 단계 업그레이드할 것으로 기대됩니다.<br>
        <span style="color:#94a3b8;">• 방배동 연립다세대: 신축 완공 후 프리미엄 반영 가능성</span><br>
        <span style="color:#94a3b8;">• 4호선 이수역·7호선 내방역 도보권 가치 부각</span><br>
        <span style="color:#94a3b8;">• 방배7·13·14·15구역 등 후속 재건축 파급 효과 주목</span>
      </div>
    </div>
""".strip()

# ── impact detail cards ───────────────────────────────────────────────────────
IMPACT_DETAILS = """
    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">정비구역 지정 (2010.09)</div>
        <div class="idc-phase" style="background:#1e3a5f20; color:#60a5fa;">확정 공고</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up2">급등 ↑↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">6~12개월</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">투자 목적 외지인</span></div>
        <div class="idc-row"><span class="idc-key">방배5구역 추정 상승률</span><span class="idc-val" style="color:#ef4444;">+15~20%</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">재건축 확정으로 불확실성 제거</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">조합설립 인가 (2012.05)</div>
        <div class="idc-phase" style="background:#7c3aed20; color:#a78bfa;">조직 확정</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up2">급등 ↑↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">3~6개월 급등 후 안정</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">입주권 목적 매수</span></div>
        <div class="idc-row"><span class="idc-key">방배5구역 추정 상승률</span><span class="idc-val" style="color:#ef4444;">+10~20%</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">법적 조합원 자격 확정, 입주권 거래 가능</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">사업시행 인가 (2013.07)</div>
        <div class="idc-phase" style="background:#be123c20; color:#fb7185;">인허가</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up1">상승 ↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">1~3개월</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">단기 차익 투자자</span></div>
        <div class="idc-row"><span class="idc-key">방배5구역 추정 상승률</span><span class="idc-val" style="color:#f59e0b;">+5~10%</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">사업 확정, 분양 시기 예측 가능</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">관리처분 인가 (2016.07)</div>
        <div class="idc-phase" style="background:#b4530920; color:#fbbf24;">이주 개시</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-wait">거래 중단 ⏸</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">이주 기간 전체 (~6년)</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">거의 없음 (이주 수요)</span></div>
        <div class="idc-row"><span class="idc-key">거래량 변화</span><span class="idc-val" style="color:#94a3b8;">89건(2018Q3) → 5건(2022Q4)</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">조합원 이주, 기존 주택 철거 진행</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">착공 (2022.07)</div>
        <div class="idc-phase" style="background:#d9770620; color:#fbbf24;">공사 시작</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-dn1">하락 ↓</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">착공~준공 (~4년)</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">실수요자 (임시 이주)</span></div>
        <div class="idc-row"><span class="idc-key">인근 연립 거래량</span><span class="idc-val" style="color:#94a3b8;">월 31→16건으로 급감</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">소음·먼지 및 인근 이주 수요 소멸</span></div>
      </div>
    </div>

    <div class="impact-detail-card">
      <div class="idc-header">
        <div class="idc-title">준공·입주 예정 (2026.09)</div>
        <div class="idc-phase" style="background:#05692220; color:#34d399;">입주</div>
      </div>
      <div class="idc-rows">
        <div class="idc-row"><span class="idc-key">시세 영향</span><span class="idc-val impact-up2">급등 예상 ↑↑</span></div>
        <div class="idc-row"><span class="idc-key">지속 기간</span><span class="idc-val">입주 후 1~2년</span></div>
        <div class="idc-row"><span class="idc-key">주요 매수자</span><span class="idc-val">신축 프리미엄 수요자</span></div>
        <div class="idc-row"><span class="idc-key">예상 가격대</span><span class="idc-val" style="color:#34d399;">84㎡ 30억+ 예상</span></div>
        <div class="idc-row"><span class="idc-key">근거</span><span class="idc-val" style="color:#64748b; font-size:10px;">3,064세대 대단지 입주, 방배동 인프라 업그레이드</span></div>
      </div>
    </div>
""".strip()

# ── config dict ───────────────────────────────────────────────────────────────
config = {
    "apt_name": "디에이치방배",
    "zone_name": "방배5구역",
    "zone_type": "재건축",
    "location": "서울 서초구 방배동",
    "umd_nm": "방배동",
    "sgg_cd": "11650",
    "data_range": "2006.01 ~ 2026.04",
    "total_units": "3,064세대",
    "scale": "29개동 / 최고 33층",
    "move_in_date": "2026.09",
    "builder": "현대건설",
    "supply_sizes": ["59㎡", "84㎡", "101㎡", "114㎡", "143㎡"],
    "member_units": 1821,
    "general_units": 1244,
    "approx_gongsi_price": "400~600만원/㎡",
    "management_date": "2016.07",

    "event_indices": {
        "정비구역": 18,
        "조합설립": 25,
        "사업시행": 30,
        "관리처분": 42,
        "착공": 66,
        "입주": 81
    },

    "timeline_events": [
        {"date": "2004.12", "label": "추진위원회\n구성", "desc": "서초구청\n재건축 추진위 승인", "color_class": "gray"},
        {"date": "2010.09", "label": "정비구역\n지정", "desc": "방배5구역\n176,496㎡", "color_class": "blue"},
        {"date": "2012.05", "label": "조합설립\n인가", "desc": "주민 동의율\n충족 후 설립", "color_class": "purple"},
        {"date": "2013.07", "label": "사업시행\n인가", "desc": "서초구청\n사업계획 승인", "color_class": "red"},
        {"date": "2016.07", "label": "관리처분\n인가", "desc": "이주·철거\n본격 시작", "color_class": "yellow"},
        {"date": "2016~2022", "label": "이주·철거\n진행", "desc": "기존 단독주택\n전면 철거", "color_class": "yellow2"},
        {"date": "2022.07", "label": "착공", "desc": "현대건설\n공사 시작", "color_class": "orange"},
        {"date": "2026.09", "label": "준공·입주", "desc": "디에이치방배\n3,064세대", "color_class": "green"}
    ],

    "pre_steps": [
        {
            "time": "~1990년대 후반",
            "time_color": "#475569",
            "tag": "시기 미상",
            "tag_class": "tag-unknown",
            "title": "주민 비공식 논의 시작",
            "body": "방배동 단독주택 노후화 심화. 인근 방배 다른 구역의 재건축 사례를 보며 방배5구역 주민들이 자체적으로 재건축 가능성을 검토하기 시작."
        },
        {
            "time": "~2001~2003",
            "time_color": "#475569",
            "tag": "시기 추정",
            "tag_class": "tag-unknown",
            "title": "서울시 도시·주거환경정비 기본계획 반영 건의",
            "body": "서울시가 수립하는 10년 단위 기본계획에 방배5구역을 정비예정구역 후보로 포함시키기 위해 주민 대표 또는 서초구청이 건의. 이 시기부터 간헐적 호가 상승 시작."
        },
        {
            "time": "~2003~2004",
            "time_color": "#475569",
            "tag": "추정",
            "tag_class": "tag-approx",
            "title": "정비기본계획 공람 공고",
            "body": "서울시가 기본계획안을 공람 공고. 방배5구역을 포함한 서초구 단독주택지 정비계획이 포함됨. 이 시점부터 매수 문의 본격 증가."
        },
        {
            "time": "2004.12.16",
            "time_color": "#60a5fa",
            "tag": "공식 확정",
            "tag_class": "tag-chart",
            "title": "재건축추진위원회 구성 승인",
            "body": "서초구청으로부터 방배5구역 재건축추진위원회 구성을 공식 승인 받음. 이후 정비구역 지정을 위한 주민 동의 활동 본격화. MOLIT 실거래 데이터 제공 시작(2006.01)과 시기가 가까워 이 무렵부터 가격 추이 추적이 가능."
        }
    ],

    "event_flow": [
        {"date": "~2001~2003", "date_color": "#475569", "title": "기본계획\n공람 공고", "impact_class": "impact-flat", "impact_symbol": "~", "reason": "소문 단계\n단독 호가만 반응", "pre_data": True},
        {"date": "2004.12", "date_color": "#475569", "title": "추진위\n구성 승인", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "공식 추진 시작\n기대감 본격화", "pre_data": True},
        {"date": "2010.09", "date_color": "#60a5fa", "title": "정비구역\n지정·고시", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "서울시 확정 고시\n실수요·투자 유입", "pre_data": False},
        {"date": "2012.05", "date_color": "#a78bfa", "title": "조합설립\n인가", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "법적 주체 확정\n입주권 거래 시작", "pre_data": False},
        {"date": "2013.07", "date_color": "#fb7185", "title": "사업시행\n인가", "impact_class": "impact-up1", "impact_symbol": "↑", "reason": "인허가 완료\n분양 기대감 반영", "pre_data": False},
        {"date": "2016.07", "date_color": "#fbbf24", "title": "관리처분\n인가", "impact_class": "impact-wait", "impact_symbol": "⏸", "reason": "이주 개시\n거래 사실상 중단", "pre_data": False},
        {"date": "2022.07", "date_color": "#fbbf24", "title": "착공", "impact_class": "impact-dn1", "impact_symbol": "↓", "reason": "공사 소음·먼지\n인근 이주 수요 소멸", "pre_data": False},
        {"date": "2026.09", "date_color": "#34d399", "title": "준공·입주\n(예정)", "impact_class": "impact-up2", "impact_symbol": "↑↑", "reason": "신축 프리미엄\n방배동 시세 재편", "pre_data": False}
    ],

    "chart_area_label": "방배5구역 인근 (880~1060번지)",

    "villa_stats": [
        {"label": "투룸 평균가 (관리처분→현재)", "value": "3.83억 → 7.49억", "change": "▲ +95%", "change_color": "#34d399"},
        {"label": "쓰리룸 평균가 (관리처분→현재)", "value": "5.94억 → 8.60억", "change": "▲ +45%", "change_color": "#34d399"},
        {"label": "거래량 최고 (2018Q3)", "value": "89건", "change": "이주 전 마지막 활황", "change_color": "#fbbf24"},
        {"label": "거래량 최저 (2022Q4)", "value": "5건", "change": "착공 직후 급감", "change_color": "#94a3b8"}
    ],

    "villa_notice": (
        "이 데이터는 방배5구역 인근(방배동 880~1060번지) 연립다세대 실거래 통계입니다. "
        "방배5구역 단독주택 재건축 사업의 직접 영향권 내 거래만 집계하여 방배동 전체 대비 더 정밀한 시세 흐름을 반영합니다. "
        "관리처분 인가(2016.07) 이후 이주 기간에는 거래 건수가 급감하여 일부 분기 데이터가 null 처리됩니다."
    ),

    "house_stats": [
        {"label": "2016년 평균가 (관리처분 前)", "value": "17.5억원", "change": "연 103건 거래", "change_color": "#94a3b8"},
        {"label": "2021년 평균가", "value": "34.9억원", "change": "▲ 부동산 활황 최고점", "change_color": "#34d399"},
        {"label": "2025년 평균가", "value": "43.0억원", "change": "▲ 역대 최고치 경신", "change_color": "#34d399"},
        {"label": "거래량 최저 (2024년)", "value": "5건", "change": "공사 중 인근 수요 감소", "change_color": "#94a3b8"}
    ],

    "supply_stats": [
        {"label": "59㎡ (조합원 686 + 일반 215)", "value": "901세대", "change": "전체의 29%", "change_color": "#94a3b8"},
        {"label": "84㎡ (조합원 218 + 일반 956)", "value": "1,174세대", "change": "전체의 38% — 주력 평형", "change_color": "#60a5fa"},
        {"label": "101㎡ (조합원 558 + 일반 58)", "value": "616세대", "change": "전체의 20%", "change_color": "#94a3b8"},
        {"label": "114㎡ 이상 (조합원 359 + 일반 15)", "value": "374세대", "change": "전체의 12%", "change_color": "#94a3b8"}
    ],

    "alloc_table_rows_html": ALLOC_ROWS,
    "investment_cards_html": INVESTMENT_CARDS,
    "impact_details_html": IMPACT_DETAILS,

    "data_source_notice": (
        "국토교통부 실거래가 공개시스템 (MOLIT) API — 연립다세대·단독다가구 실거래 기반. "
        "분기별 거래 2건 미만은 null 처리. 연립다세대는 방배동 880~1060번지(방배5구역 인근) 필터 적용."
    ),

    "footer_text": "생성일: 2026-05-20 · 방배5구역(디에이치방배) 재건축 분석"
}

out = "docs/templates/config_bangbae5.json"
with open(out, "w", encoding="utf-8") as f:
    json.dump(config, f, ensure_ascii=False, indent=2)

print(f"Written: {out}")
