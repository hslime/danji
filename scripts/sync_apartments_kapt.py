#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
K-apt(국토부 공동주택 정보)에서 단지 부가정보를 받아 complexes 테이블에 채운다.

실거래(RTMS)엔 세대수 등이 없어 아래 컬럼을 K-apt API로 채운다(참조데이터 — 수동 실행).
  total_households 세대수  total_dong_count 동수  use_approval_date 사용승인일
  sale_type 분양형태  heat_type 난방방식  total_parking 총주차대수  kapt_code 매칭코드

── 매칭(주소 우선) ──────────────────────────────────────────────────────────
실거래 apt_seq ≠ K-apt kaptCode 이므로 같은 시군구 안에서:
  ① 지번(동+본번) 완전일치   ② 도로명(로/길+번호) 완전일치   ③ 단지명 LCS(숫자토큰 가드)
지번·도로명은 1차/2차, 1~N단지 같은 형제 단지를 정확히 구분한다(이름 LCS의 오매칭 해결).

── 캐시 ─────────────────────────────────────────────────────────────────────
kaptCode별 기본/상세정보를 kapt_units 테이블에 캐시한다. 쿼터 초과로 중단돼도
다시 실행하면 캐시된 건 재호출하지 않고 이어서 채운다.

필요 서비스(공공데이터포털 활용신청, MOLIT_API_KEY):
  단지목록 15057332 (AptListService3/getSigunguAptList3)
  기본/상세 15058453 (AptBasisInfoServiceV4/getAphusBassInfoV4·getAphusDtlInfoV4)
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
import time
from pathlib import Path

import requests

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

BASE = "https://apis.data.go.kr/1613000"
LIST_URL = f"{BASE}/AptListService3/getSigunguAptList3"
BASIS_URL = f"{BASE}/AptBasisInfoServiceV4/getAphusBassInfoV4"
DETAIL_URL = f"{BASE}/AptBasisInfoServiceV4/getAphusDtlInfoV4"

NEW_COLUMNS = {
    "total_dong_count": "INTEGER",
    "use_approval_date": "TEXT",
    "sale_type": "TEXT",
    "heat_type": "TEXT",
    "total_parking": "INTEGER",
    "kapt_code": "TEXT",
    "kapt_match": "TEXT",  # 매칭 근거: jibun | road | name
}


def ensure_schema(conn: sqlite3.Connection) -> None:
    existing = {r[1] for r in conn.execute("PRAGMA table_info(complexes)")}
    for col, typ in NEW_COLUMNS.items():
        if col not in existing:
            conn.execute(f"ALTER TABLE complexes ADD COLUMN {col} {typ}")
    conn.execute(
        """CREATE TABLE IF NOT EXISTS kapt_units (
             kapt_code TEXT PRIMARY KEY, kapt_name TEXT,
             dong TEXT, jibun_bonbun TEXT, road_name TEXT, road_no TEXT,
             households INTEGER, dong_count INTEGER, use_date TEXT,
             sale_type TEXT, heat_type TEXT, parking INTEGER,
             detail_done INTEGER DEFAULT 0, lawd_cd TEXT )"""
    )
    conn.commit()


# ── 텍스트/주소 파싱 ──────────────────────────────────────────────────────────

def norm(s: str | None) -> str:
    return re.sub(r"[^가-힣0-9]", "", s or "")


def num_tokens(s: str | None) -> set[str]:
    return set(re.findall(r"\d+", s or ""))


def lcs_len(a: str, b: str) -> int:
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    best = 0
    for i in range(len(a)):
        cur = [0] * (len(b) + 1)
        for j in range(len(b)):
            if a[i] == b[j]:
                cur[j + 1] = prev[j] + 1
                best = max(best, cur[j + 1])
        prev = cur
    return best


def jibun_key(addr: str | None) -> tuple[str, str] | None:
    """'…가락동 140 …' 또는 '가락동 140' → ('가락동','140'). 동+본번."""
    if not addr:
        return None
    toks = addr.split()
    for i, t in enumerate(toks[:-1]):
        if t[-1] in "동가리" and re.match(r"^\D*\d", toks[i + 1]):
            m = re.match(r"(\d+)", toks[i + 1])
            if m:
                return (t, m.group(1))
    return None


def road_key(addr: str | None) -> tuple[str, str] | None:
    """'…동남로 193' 또는 '동남로 193' → ('동남로','193'). 로/길+번호."""
    if not addr:
        return None
    toks = addr.split()
    for i, t in enumerate(toks[:-1]):
        if (t.endswith("로") or t.endswith("길")) and re.match(r"^\d", toks[i + 1]):
            m = re.match(r"(\d+(?:-\d+)?)", toks[i + 1])
            if m:
                return (t, m.group(1))
    return None


def to_int(v) -> int | None:
    if v is None:
        return None
    s = str(v).replace(",", "").strip()
    if not s:
        return None
    try:
        return int(float(s))
    except (ValueError, TypeError):
        return None


# ── API ──────────────────────────────────────────────────────────────────────

def _request(url: str, params: dict, key: str, retries: int = 2) -> dict | None:
    last = None
    for attempt in range(1, retries + 1):
        try:
            r = requests.get(url, params={**params, "serviceKey": key, "_type": "json"},
                             timeout=(4, 12))
            if r.status_code == 200:
                try:
                    return r.json()
                except ValueError:
                    last = f"non-JSON: {r.text[:100]}"
            else:
                last = f"HTTP{r.status_code}: {r.text[:100].strip()}"
                if r.status_code in (403, 500):
                    break
        except requests.RequestException as exc:
            last = str(exc)
        time.sleep(0.4 * attempt)
    return {"__error__": last}


def _items(js) -> list:
    if not js or "__error__" in js:
        return []
    body = (js.get("response") or {}).get("body") or {}
    items = body.get("items")
    if items is None:
        return []
    if isinstance(items, dict):
        it = items.get("item", [])
        return it if isinstance(it, list) else [it]
    return items if isinstance(items, list) else [items]


def _item(js):
    if not js or "__error__" in js:
        return None
    body = (js.get("response") or {}).get("body") or {}
    item = body.get("item")
    if isinstance(item, list):
        return item[0] if item else None
    return item if isinstance(item, dict) else None


def fetch_kapt_list(lawd_cd: str, key: str, delay: float) -> list[dict]:
    out, page, num = [], 1, 300
    while True:
        js = _request(LIST_URL, {"sigunguCode": lawd_cd, "pageNo": page, "numOfRows": num}, key)
        rows = _items(js)
        if not rows:
            break
        out.extend(rows)
        total = (((js or {}).get("response") or {}).get("body") or {}).get("totalCount") or 0
        if page * num >= int(total or 0):
            break
        page += 1
        time.sleep(delay)
    return out


# ── 메인 ──────────────────────────────────────────────────────────────────────

def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

    ap = argparse.ArgumentParser(description="K-apt 단지 부가정보 동기화(주소 기반 매칭)")
    ap.add_argument("--db-path", default="data/apt.db")
    ap.add_argument("--regions", nargs="*", help="특정 lawd_cd만 (기본: 활성 지역 전체)")
    ap.add_argument("--min-score", type=int, default=5, help="이름 LCS 최소 점수(주소 실패 시 fallback)")
    ap.add_argument("--delay", type=float, default=0.15, help="API 호출 간격(초)")
    ap.add_argument("--no-parking", action="store_true", help="상세정보(주차) 조회 생략")
    args = ap.parse_args()

    from src.config import load_config
    key = load_config()["api_key"]

    conn = sqlite3.connect(args.db_path)
    conn.row_factory = sqlite3.Row
    ensure_schema(conn)

    if args.regions:
        regions = args.regions
    else:
        regions = [r[0] for r in conn.execute(
            "SELECT lawd_cd FROM regions WHERE is_active=1 AND lawd_cd IN "
            "(SELECT DISTINCT lawd_cd FROM complexes) ORDER BY lawd_cd")]

    print(f"[INFO] 대상 지역 {len(regions)}개 | 주차조회={not args.no_parking}")
    st = {"jibun": 0, "road": 0, "name": 0, "unmatched": 0, "api_err": 0}

    for idx, lawd in enumerate(regions, 1):
        comps = list(conn.execute(
            "SELECT apt_seq, name, address, road_address, build_year FROM complexes WHERE lawd_cd=?",
            (lawd,)))
        if not comps:
            continue
        kapt = fetch_kapt_list(lawd, key, args.delay)
        print(f"[{idx}/{len(regions)}] {lawd}: 우리 {len(comps)} / K-apt {len(kapt)}")
        if not kapt:
            st["api_err"] += 1
            continue

        # 1) 이 지역 K-apt 전 단지 기본정보를 캐시(없는 것만 조회)
        for k in kapt:
            kc = k.get("kaptCode")
            if not kc:
                continue
            cached = conn.execute("SELECT 1 FROM kapt_units WHERE kapt_code=?", (kc,)).fetchone()
            if cached:
                continue
            bj = _item(_request(BASIS_URL, {"kaptCode": kc}, key)) or {}
            jk = jibun_key(bj.get("kaptAddr"))
            rk = road_key(bj.get("doroJuso"))
            conn.execute(
                """INSERT OR REPLACE INTO kapt_units
                   (kapt_code,kapt_name,dong,jibun_bonbun,road_name,road_no,households,
                    dong_count,use_date,sale_type,heat_type,lawd_cd)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (kc, bj.get("kaptName") or k.get("kaptName"),
                 jk[0] if jk else None, jk[1] if jk else None,
                 rk[0] if rk else None, rk[1] if rk else None,
                 to_int(bj.get("kaptdaCnt")), to_int(bj.get("kaptDongCnt")),
                 bj.get("kaptUsedate"), bj.get("codeSaleNm"), bj.get("codeHeatNm"), lawd))
            time.sleep(args.delay)
        conn.commit()

        # 2) 이 지역 캐시로 주소/이름 인덱스 구성
        units = list(conn.execute("SELECT * FROM kapt_units WHERE lawd_cd=?", (lawd,)))
        # 주소 인덱스 — 같은 키에 2개 이상 단지가 걸리면 모호(ambiguous)로 표시해 매칭에서 제외.
        # (지번 본번은 한 번지 블록에 여러 단지가 있을 수 있어 충돌 → 도로명 번호가 더 정밀)
        by_jibun, by_road = {}, {}
        jibun_amb, road_amb = set(), set()
        for uu in units:
            if uu["dong"] and uu["jibun_bonbun"]:
                jk = (uu["dong"], uu["jibun_bonbun"])
                if jk in by_jibun:
                    jibun_amb.add(jk)
                by_jibun[jk] = uu
            if uu["road_name"] and uu["road_no"]:
                rk = (uu["road_name"], uu["road_no"])
                if rk in by_road:
                    road_amb.add(rk)
                by_road[rk] = uu
        unit_norm = [(uu, norm(uu["kapt_name"]), num_tokens(uu["kapt_name"])) for uu in units]

        # 3) 우리 단지 매칭
        for c in comps:
            u = how = None
            # ① 도로명(로/길+번호) 유일 매칭 — 가장 정밀
            rk = road_key(c["road_address"])
            if rk and rk in by_road and rk not in road_amb:
                u, how = by_road[rk], "road"
            # ② 지번(동+본번) 유일 매칭 — 충돌(같은 본번 복수단지) 시 제외
            if u is None:
                jk = jibun_key(c["address"])
                if jk and jk in by_jibun and jk not in jibun_amb:
                    u, how = by_jibun[jk], "jibun"
            if u is None:  # ③ fallback: 이름 LCS + 숫자토큰 가드
                cn, ct = norm(c["name"]), num_tokens(c["name"])
                best, bs = None, -1
                for cand, kn, kt in unit_norm:
                    if not kn or (ct and kt and not (ct & kt)):
                        continue
                    s = lcs_len(cn, kn)
                    if s > bs:
                        best, bs = cand, s
                if best is not None and bs >= args.min_score:
                    # 이름 매칭은 연도 교차검증으로 오매칭 방지
                    uy = best["use_date"]
                    if not (c["build_year"] and uy and len(str(uy)) >= 4
                            and abs(int(c["build_year"]) - int(str(uy)[:4])) > 2):
                        u, how = best, "name"
            if u is None:
                st["unmatched"] += 1
                continue
            st[how] += 1

            parking = u["parking"]
            if not args.no_parking and not u["detail_done"]:
                dtl = _item(_request(DETAIL_URL, {"kaptCode": u["kapt_code"]}, key)) or {}
                g, ug = to_int(dtl.get("kaptdPcnt")), to_int(dtl.get("kaptdPcntu"))
                parking = (g or 0) + (ug or 0) if (g is not None or ug is not None) else None
                conn.execute("UPDATE kapt_units SET parking=?, detail_done=1 WHERE kapt_code=?",
                             (parking, u["kapt_code"]))
                time.sleep(args.delay)

            conn.execute(
                """UPDATE complexes SET total_households=?, total_dong_count=?, use_approval_date=?,
                     sale_type=?, heat_type=?, total_parking=?, kapt_code=?, kapt_match=?,
                     updated_at=CURRENT_TIMESTAMP WHERE apt_seq=?""",
                (u["households"], u["dong_count"], u["use_date"], u["sale_type"], u["heat_type"],
                 parking, u["kapt_code"], how, c["apt_seq"]))
        conn.commit()

    conn.close()
    print(f"\n[DONE] 지번매칭 {st['jibun']} / 도로명 {st['road']} / 이름 {st['name']} "
          f"/ 미매칭 {st['unmatched']} / 지역API오류 {st['api_err']}")


if __name__ == "__main__":
    main()
