#!/usr/bin/env python3
"""
gen_redev_page.py — Render redevelopment analysis HTML from template + config.

Usage:
    python scripts/redev/gen_redev_page.py \
        --config config.json \
        --data docs/templates/_chart_data_zone.js \
        --template docs/templates/redev_template.html \
        --out docs/zone_redevelopment.html
"""

import argparse
import json
import re
from pathlib import Path


# ── HTML fragment builders ────────────────────────────────────────────────────

def pre_steps_html(pre_steps: list) -> str:
    parts = []
    for s in pre_steps:
        tag_class = s.get("tag_class", "tag-unknown")
        tag = s.get("tag", "")
        parts.append(f"""
      <div class="pre-step">
        <div class="ps-time" style="color:{s['time_color']};">
          {s['time']}<span class="ps-tag {tag_class}">{tag}</span>
        </div>
        <div class="ps-body">
          <strong>{s['title']}</strong><br>
          {s['body']}
        </div>
      </div>""")
    return "\n".join(parts)


_TL_COLOR = {
    "gray":    ("#64748b", "#374151", "#0f1117"),
    "blue":    ("#60a5fa", "#1d4ed8", "#1e3a5f"),
    "purple":  ("#a78bfa", "#7c3aed", ""),
    "red":     ("#fb7185", "#be123c", ""),
    "yellow":  ("#fbbf24", "#b45309", ""),
    "yellow2": ("#fbbf24", "#ca8a04", ""),
    "orange":  ("#fbbf24", "#d97706", ""),
    "green":   ("#34d399", "#059669", "#052e22"),
}


def timeline_items_html(events: list) -> str:
    parts = []
    for ev in events:
        date_color, border_color, bg_color = _TL_COLOR.get(ev.get("color_class", "gray"), ("#94a3b8", "#374151", ""))
        bg_style = f" background:{bg_color};" if bg_color else ""
        label = ev["label"].replace("\n", "<br>")
        desc = ev["desc"].replace("\n", "<br>")
        parts.append(f"""
      <div class="tl-item">
        <div class="tl-dot" style="border-color:{border_color};{bg_style}"></div>
        <div class="tl-content">
          <div class="tl-date" style="color:{date_color};">{ev['date']}</div>
          <div class="tl-label">{label}</div>
          <div class="tl-desc">{desc}</div>
        </div>
      </div>""")
    return "\n".join(parts)


def event_flow_html(events: list) -> str:
    parts = []
    for ev in events:
        pre_cls = " pre-data" if ev.get("pre_data") else ""
        pre_badge = '\n      <div class="pre-chart-badge">차트 이전</div>' if ev.get("pre_data") else ""
        title = ev["title"].replace("\n", "<br>")
        reason = ev["reason"].replace("\n", "<br>")
        parts.append(f"""
    <div class="ef-card{pre_cls}">
      <div class="ef-date" style="color:{ev['date_color']};">{ev['date']}</div>
      <div class="ef-title">{title}</div>
      <div class="ef-impact {ev['impact_class']}">{ev['impact_symbol']}</div>
      <div class="ef-reason">{reason}</div>{pre_badge}
    </div>""")
    return "\n".join(parts)


def event_legend_html(events: list) -> str:
    _LEGEND_COLOR = {
        "gray": "#64748b", "blue": "#3b82f6", "purple": "#a78bfa",
        "red": "#fb7185", "yellow": "#fbbf24", "yellow2": "#fbbf24",
        "orange": "#f59e0b", "green": "#10b981",
    }
    _LEGEND_LABEL = {
        "gray": "정비예정구역 지정", "blue": "정비구역 지정", "purple": "조합설립 인가",
        "red": "사업시행 인가", "yellow": "관리처분 인가", "orange": "착공", "green": "입주",
    }
    parts = ['      <span>주요 이벤트:</span>']
    for ev in events:
        cc = ev.get("color_class", "gray")
        color = _LEGEND_COLOR.get(cc, "#94a3b8")
        label_base = _LEGEND_LABEL.get(cc, ev["label"].replace("\n", " "))
        label = f"{label_base} ({ev['date']})"
        ev_class = ""
        if cc == "orange":
            ev_class = " ev-착공"
        elif cc == "green":
            ev_class = " ev-입주"
        parts.append(f'      <div class="ev{ev_class}" style="--c:{color}">{label}</div>')
    return "\n".join(parts)


_REQUIRED_IDX = ["예정구역", "정비구역", "조합설립", "사업시행", "관리처분", "착공", "입주"]


def chart_data_js(config: dict, data_js_path: Path) -> str:
    data_js = data_js_path.read_text(encoding="utf-8")

    provided = config.get("event_indices", {})
    idx_lines = []
    for key in _REQUIRED_IDX:
        label = f"IDX_{key}"
        val = provided.get(key, "null")
        idx_lines.append(f"const {label:<15} = {val};")

    return f"""// 실거래 데이터 (gen_redev_data.py 생성)
{data_js}

// 주요 이벤트 인덱스 (QUARTERS 배열 기준, 0-indexed)
{chr(10).join(idx_lines)}"""


def stat_boxes(items: list) -> str:
    parts = []
    for it in items:
        change_color = it.get("change_color", "#94a3b8")
        parts.append(f"""
    <div class="stat-box">
      <div class="label">{it['label']}</div>
      <div class="value">{it['value']}</div>
      <div class="change" style="color:{change_color};">{it['change']}</div>
    </div>""")
    return "\n".join(parts)


# ── Main renderer ─────────────────────────────────────────────────────────────

def render(template: str, config: dict, data_js_path: Path) -> str:
    c = config

    timeline_events = c.get("timeline_events", [])
    # Only include timeline events that have a defined color in the legend
    legend_events = [ev for ev in timeline_events if ev.get("color_class") not in ("yellow2",)]

    zone_name = c["zone_name"]
    apt_name = c["apt_name"]

    replacements = {
        "%%PAGE_TITLE%%": f"{apt_name} | {zone_name} 재건축 조사",
        "%%HERO_LOCATION_TAG%%": f"{c['location']} | {c['zone_type']} 조사",
        "%%APT_NAME%%": apt_name,
        "%%ZONE_FULL_LABEL%%": f"{zone_name} {c['zone_type']}",
        "%%DATA_RANGE%%": c["data_range"],
        "%%META_TOTAL_UNITS%%": c["total_units"],
        "%%META_APT_NAME_LAB%%": f"{apt_name} 총 규모",
        "%%META_SCALE%%": c["scale"],
        "%%META_MOVE_IN%%": c["move_in_date"],
        "%%META_BUILDER%%": c["builder"],
        "%%ZONE_NAME%%": zone_name,
        "%%PRE_STEPS_HTML%%": pre_steps_html(c.get("pre_steps", [])),
        "%%TIMELINE_ITEMS_HTML%%": timeline_items_html(timeline_events),
        "%%TIMELINE_NOTICE_BODY%%": (
            f"{zone_name}은 정비예정구역 지정 후 {apt_name} 입주를 완료했습니다."
        ),
        "%%EVENT_FLOW_HTML%%": event_flow_html(c.get("event_flow", [])),
        "%%IMPACT_DETAILS_HTML%%": c.get("impact_details_html", "<!-- 세부 영향 카드 미제공 -->"),
        "%%UMD_NM%%": c["umd_nm"],
        "%%CHART_AREA_LABEL%%": c.get("chart_area_label", f"{c['umd_nm']} 전체"),
        "%%EVENT_LEGEND_HTML%%": event_legend_html(legend_events),
        "%%VILLA_STATS_HTML%%": stat_boxes(c.get("villa_stats", [])),
        "%%VILLA_NOTICE%%": c.get("villa_notice", f"이 데이터는 {c['umd_nm']} 전체 연립다세대 거래 통계입니다."),
        "%%HOUSE_STATS_HTML%%": stat_boxes(c.get("house_stats", [])),
        "%%INVESTMENT_CARDS_HTML%%": c.get("investment_cards_html", ""),
        "%%DATA_SOURCE_NOTICE%%": c.get("data_source_notice", "국토교통부 실거래가 공개시스템 (MOLIT) API"),
        "%%ALLOC_ZONE_NAME%%": zone_name,
        "%%ALLOC_TABLE_ROWS%%": c.get("alloc_table_rows_html", ""),
        "%%SUPPLY_STATS_HTML%%": stat_boxes(c.get("supply_stats", [])),
        "%%FOOTER_TEXT%%": c.get("footer_text", f"생성일: {__import__('datetime').date.today()} · {zone_name} 재건축 분석"),
        "%%CHART_DATA_JS%%": chart_data_js(c, data_js_path),
    }

    result = template
    for key, value in replacements.items():
        result = result.replace(key, value)

    remaining = re.findall(r"%%\w+%%", result)
    if remaining:
        print(f"[warn] 미치환 placeholder 남음: {set(remaining)}")
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config",   required=True, help="Config JSON 파일 경로")
    ap.add_argument("--data",     required=True, help="gen_redev_data.py 출력 JS 파일")
    ap.add_argument("--template", required=True, help="HTML 템플릿 파일")
    ap.add_argument("--out",      required=True, help="출력 HTML 파일")
    args = ap.parse_args()

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    template = Path(args.template).read_text(encoding="utf-8")
    data_js_path = Path(args.data)

    html = render(template, config, data_js_path)

    Path(args.out).write_text(html, encoding="utf-8")
    print(f"[gen_redev_page] Written: {args.out}")


if __name__ == "__main__":
    main()
