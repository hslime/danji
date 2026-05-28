# -*- coding: utf-8 -*-
import hashlib
import os
import re
import time
import xml.etree.ElementTree as ET

import requests

from .db import (
    count_month_rows, update_ingestion_status, upsert_transaction,
    count_villa_month_rows, update_villa_ingestion_status, upsert_villa_transaction,
    count_house_month_rows, update_house_ingestion_status, upsert_house_transaction,
)


def month_range(start_yyyymm, end_yyyymm):
    start_y = int(start_yyyymm[:4])
    start_m = int(start_yyyymm[4:])
    end_y = int(end_yyyymm[:4])
    end_m = int(end_yyyymm[4:])

    ym = start_y * 12 + (start_m - 1)
    end = end_y * 12 + (end_m - 1)

    while ym <= end:
        y = ym // 12
        m = ym % 12 + 1
        yield f"{y:04d}{m:02d}"
        ym += 1


def _text(node):
    if node is None or node.text is None:
        return None
    value = node.text.strip()
    return value if value != "" else None


def _to_int(value):
    if value is None:
        return None
    return int(value)


def _to_float(value):
    if value is None:
        return None
    return float(value)


def _to_amount(value):
    if value is None:
        return None
    return int(value.replace(",", ""))


def _request_with_retry(base_url, params, timeout=30, retries=3, backoff=0.5) -> requests.Response:
    last_exc = None
    for attempt in range(1, retries + 1):
        try:
            return requests.get(base_url, params=params, timeout=timeout)
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(backoff * attempt)
            else:
                raise
    if last_exc:
        raise last_exc
    raise RuntimeError("Request failed without exception")


def parse_response(xml_text):
    root = ET.fromstring(xml_text)

    result_code = _text(root.find("./header/resultCode"))
    result_msg = _text(root.find("./header/resultMsg"))
    if result_code and result_code != "000":
        raise RuntimeError(f"API error {result_code}: {result_msg}")

    body = root.find("./body")
    total_count = _to_int(_text(body.find("totalCount"))) if body is not None else 0

    items_node = body.find("items") if body is not None else None
    items = items_node.findall("item") if items_node is not None else []

    rows = []
    for item in items:
        rows.append(
            {
                "apt_seq": _text(item.find("aptSeq")),
                "apt_nm": _text(item.find("aptNm")),
                "apt_dong": _text(item.find("aptDong")),
                "bonbun": _text(item.find("bonbun")),
                "bubun": _text(item.find("bubun")),
                "build_year": _to_int(_text(item.find("buildYear"))),
                "buyer_gbn": _text(item.find("buyerGbn")),
                "cdeal_day": _text(item.find("cdealDay")),
                "cdeal_type": _text(item.find("cdealType")),
                "deal_amount": _to_amount(_text(item.find("dealAmount"))),
                "deal_day": _to_int(_text(item.find("dealDay"))),
                "deal_month": _to_int(_text(item.find("dealMonth"))),
                "deal_year": _to_int(_text(item.find("dealYear"))),
                "dealing_gbn": _text(item.find("dealingGbn")),
                "estate_agent_sgg_nm": _text(item.find("estateAgentSggNm")),
                "exclu_use_ar": _to_float(_text(item.find("excluUseAr"))),
                "floor": _to_int(_text(item.find("floor"))),
                "jibun": _text(item.find("jibun")),
                "land_cd": _text(item.find("landCd")),
                "land_leasehold_gbn": _text(item.find("landLeaseholdGbn")),
                "rgst_date": _text(item.find("rgstDate")),
                "road_nm": _text(item.find("roadNm")),
                "road_nm_bonbun": _text(item.find("roadNmBonbun")),
                "road_nm_bubun": _text(item.find("roadNmBubun")),
                "road_nm_cd": _text(item.find("roadNmCd")),
                "road_nm_seq": _text(item.find("roadNmSeq")),
                "road_nm_sgg_cd": _text(item.find("roadNmSggCd")),
                "road_nmb_cd": _text(item.find("roadNmbCd")),
                "sgg_cd": _text(item.find("sggCd")),
                "sler_gbn": _text(item.find("slerGbn")),
                "umd_cd": _text(item.find("umdCd")),
                "umd_nm": _text(item.find("umdNm")),
            }
        )

    return total_count, rows


def save_raw_xml(raw_root, lawd_cd, yyyymm, page_no, xml_text):
    path = os.path.join(raw_root, lawd_cd, yyyymm)
    os.makedirs(path, exist_ok=True)
    file_path = os.path.join(path, f"page-{page_no}.xml")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(xml_text)


def classify_ingestion_status(expected_total, fetched_rows, raw_items_count):
    expected_total = expected_total or 0
    fetched_rows = fetched_rows or 0
    raw_items_count = raw_items_count or 0

    if expected_total == 0:
        return "success", "no_data"

    if fetched_rows >= expected_total:
        if raw_items_count >= expected_total:
            return "success", "full_match"
        return "success", "db_rows_complete"

    if raw_items_count >= expected_total:
        return "success", "deduplicated_unique_conflict"

    return "partial", "raw_items_shortfall"


def ingest_month(conn, api_key, base_url, lawd_cd, yyyymm, num_of_rows, raw_xml):
    page_no = 1
    fetched_total = 0
    expected_total = None
    raw_items_count = 0

    while True:
        params = {
            "serviceKey": api_key,
            "LAWD_CD": lawd_cd,
            "DEAL_YMD": yyyymm,
            "pageNo": page_no,
            "numOfRows": num_of_rows,
        }
        response = _request_with_retry(base_url, params, timeout=30, retries=3, backoff=0.5)
        response.raise_for_status()
        xml_text = response.text

        if raw_xml == "keep":
            save_raw_xml("data/raw", lawd_cd, yyyymm, page_no, xml_text)

        total_count, rows = parse_response(xml_text)
        if expected_total is None:
            expected_total = total_count or 0

        if not rows:
            break

        raw_items_count += len(rows)

        for row in rows:
            deal_date = f"{row['deal_year']:04d}{row['deal_month']:02d}{row['deal_day']:02d}"
            is_canceled = 1 if (row.get("cdeal_type") or row.get("cdeal_day")) else 0
            upsert_transaction(
                conn,
                {
                    "lawd_cd": lawd_cd,
                    "deal_ym": yyyymm,
                    "deal_date": deal_date,
                    **row,
                    "is_canceled": is_canceled,
                },
            )
        conn.commit()

        fetched_total += len(rows)
        if fetched_total >= expected_total:
            break

        page_no += 1
        time.sleep(0.2)

    expected_total = expected_total or 0
    fetched_rows = count_month_rows(conn, lawd_cd, yyyymm)
    status, status_reason = classify_ingestion_status(expected_total, fetched_rows, raw_items_count)
    update_ingestion_status(
        conn,
        lawd_cd,
        yyyymm,
        status,
        expected_total,
        fetched_rows,
        raw_items_count,
        status_reason=status_reason,
    )


def ingest_range(conn, api_key, base_url, lawd_cd, start_yyyymm, end_yyyymm, num_of_rows, raw_xml, overwrite=False):
    cur = conn.cursor()
    for yyyymm in month_range(start_yyyymm, end_yyyymm):
        if not overwrite:
            cur.execute(
                "SELECT status FROM ingestion_month_status WHERE lawd_cd = ? AND yyyymm = ?",
                (lawd_cd, yyyymm),
            )
            row = cur.fetchone()
            if row and row[0] == "success":
                continue
        try:
            ingest_month(conn, api_key, base_url, lawd_cd, yyyymm, num_of_rows, raw_xml)
        except Exception as exc:
            update_ingestion_status(
                conn,
                lawd_cd,
                yyyymm,
                "failed",
                None,
                None,
                None,
                str(exc),
                "exception",
            )
            raise


# ── 건물 ID 합성 ────────────────────────────────────────────────────────────

def make_building_id(sgg_cd, umd_cd, bldg_nm, jibun, suffix):
    """연립다세대/단독다가구용 합성 건물 ID를 생성한다.

    동일 건물을 식별하기 위해 시군구+읍면동+건물명+지번을 조합하고
    MD5 해시로 충돌을 최소화한다.
    """
    nm = re.sub(r"\s+", "", str(bldg_nm or "")).strip()
    jb = re.sub(r"\s+", "", str(jibun or "")).strip()
    raw = f"{sgg_cd}-{umd_cd}-{nm}-{jb}"
    h = hashlib.md5(raw.encode("utf-8")).hexdigest()[:8]
    safe = re.sub(r"[^가-힣a-zA-Z0-9]", "", nm)[:10]
    return f"{sgg_cd}-{umd_cd}-{safe}-{suffix}-{h}"


# ── 연립다세대 (villa) ───────────────────────────────────────────────────────

def parse_villa_response(xml_text):
    root = ET.fromstring(xml_text)

    result_code = _text(root.find("./header/resultCode"))
    result_msg = _text(root.find("./header/resultMsg"))
    if result_code and result_code != "000":
        raise RuntimeError(f"API error {result_code}: {result_msg}")

    body = root.find("./body")
    total_count = _to_int(_text(body.find("totalCount"))) if body is not None else 0

    items_node = body.find("items") if body is not None else None
    items = items_node.findall("item") if items_node is not None else []

    rows = []
    for item in items:
        sgg_cd = _text(item.find("sggCd"))
        umd_cd = _text(item.find("umdCd"))
        bldg_nm = _text(item.find("mhouseNm"))
        jibun = _text(item.find("jibun"))
        bldg_id = make_building_id(sgg_cd, umd_cd, bldg_nm, jibun, "V")
        rows.append(
            {
                "bldg_id": bldg_id,
                "bldg_nm": bldg_nm,
                "house_type": _text(item.find("houseType")),
                "bonbun": _text(item.find("bonbun")),
                "bubun": _text(item.find("bubun")),
                "build_year": _to_int(_text(item.find("buildYear"))),
                "buyer_gbn": _text(item.find("buyerGbn")),
                "cdeal_day": _text(item.find("cdealDay")),
                "cdeal_type": _text(item.find("cdealType")),
                "deal_amount": _to_amount(_text(item.find("dealAmount"))),
                "deal_day": _to_int(_text(item.find("dealDay"))),
                "deal_month": _to_int(_text(item.find("dealMonth"))),
                "deal_year": _to_int(_text(item.find("dealYear"))),
                "dealing_gbn": _text(item.find("dealingGbn")),
                "estate_agent_sgg_nm": _text(item.find("estateAgentSggNm")),
                "exclu_use_ar": _to_float(_text(item.find("excluUseAr"))),
                "land_ar": _to_float(_text(item.find("landAr"))),
                "floor": _to_int(_text(item.find("floor"))),
                "jibun": jibun,
                "rgst_date": _text(item.find("rgstDate")),
                "road_nm": _text(item.find("roadNm")),
                "road_nm_bonbun": _text(item.find("roadNmBonbun")),
                "road_nm_bubun": _text(item.find("roadNmBubun")),
                "road_nm_cd": _text(item.find("roadNmCd")),
                "road_nm_seq": _text(item.find("roadNmSeq")),
                "road_nm_sgg_cd": _text(item.find("roadNmSggCd")),
                "road_nmb_cd": _text(item.find("roadNmbCd")),
                "sgg_cd": sgg_cd,
                "sler_gbn": _text(item.find("slerGbn")),
                "umd_cd": umd_cd,
                "umd_nm": _text(item.find("umdNm")),
            }
        )

    return total_count, rows


def ingest_villa_month(conn, api_key, base_url, lawd_cd, yyyymm, num_of_rows, raw_xml):
    page_no = 1
    fetched_total = 0
    expected_total = None
    raw_items_count = 0

    while True:
        params = {
            "serviceKey": api_key,
            "LAWD_CD": lawd_cd,
            "DEAL_YMD": yyyymm,
            "pageNo": page_no,
            "numOfRows": num_of_rows,
        }
        response = _request_with_retry(base_url, params, timeout=30, retries=3, backoff=0.5)
        response.raise_for_status()
        xml_text = response.text

        if raw_xml == "keep":
            save_raw_xml(os.path.join("data", "raw_villa"), lawd_cd, yyyymm, page_no, xml_text)

        total_count, rows = parse_villa_response(xml_text)
        if expected_total is None:
            expected_total = total_count or 0

        if not rows:
            break

        raw_items_count += len(rows)

        for row in rows:
            deal_date = f"{row['deal_year']:04d}{row['deal_month']:02d}{row['deal_day']:02d}"
            is_canceled = 1 if (row.get("cdeal_type") or row.get("cdeal_day")) else 0
            upsert_villa_transaction(
                conn,
                {
                    "lawd_cd": lawd_cd,
                    "deal_ym": yyyymm,
                    "deal_date": deal_date,
                    **row,
                    "is_canceled": is_canceled,
                },
            )
        conn.commit()

        fetched_total += len(rows)
        if fetched_total >= expected_total:
            break

        page_no += 1
        time.sleep(0.2)

    expected_total = expected_total or 0
    fetched_rows = count_villa_month_rows(conn, lawd_cd, yyyymm)
    status, status_reason = classify_ingestion_status(expected_total, fetched_rows, raw_items_count)
    update_villa_ingestion_status(
        conn, lawd_cd, yyyymm, status, expected_total, fetched_rows,
        raw_items_count, status_reason=status_reason,
    )


def ingest_villa_range(conn, api_key, base_url, lawd_cd, start_yyyymm, end_yyyymm,
                       num_of_rows, raw_xml, overwrite=False):
    cur = conn.cursor()
    for yyyymm in month_range(start_yyyymm, end_yyyymm):
        if not overwrite:
            cur.execute(
                "SELECT status FROM villa_ingestion_status WHERE lawd_cd = ? AND yyyymm = ?",
                (lawd_cd, yyyymm),
            )
            row = cur.fetchone()
            if row and row[0] == "success":
                continue
        try:
            ingest_villa_month(conn, api_key, base_url, lawd_cd, yyyymm, num_of_rows, raw_xml)
        except Exception as exc:
            update_villa_ingestion_status(
                conn, lawd_cd, yyyymm, "failed", None, None, None, str(exc), "exception",
            )
            raise


# ── 단독다가구 (house) ───────────────────────────────────────────────────────

def parse_house_response(xml_text):
    root = ET.fromstring(xml_text)

    result_code = _text(root.find("./header/resultCode"))
    result_msg = _text(root.find("./header/resultMsg"))
    if result_code and result_code != "000":
        raise RuntimeError(f"API error {result_code}: {result_msg}")

    body = root.find("./body")
    total_count = _to_int(_text(body.find("totalCount"))) if body is not None else 0

    items_node = body.find("items") if body is not None else None
    items = items_node.findall("item") if items_node is not None else []

    rows = []
    for item in items:
        sgg_cd = _text(item.find("sggCd"))
        umd_nm = _text(item.find("umdNm"))
        jibun = _text(item.find("jibun"))
        # 단독다가구 API는 건물명 미제공 → 동+지번으로 대체
        bldg_nm = f"{umd_nm} {jibun}".strip() if (umd_nm or jibun) else None
        bldg_id = make_building_id(sgg_cd, None, bldg_nm, jibun, "H")
        rows.append(
            {
                "bldg_id": bldg_id,
                "bldg_nm": bldg_nm,
                "house_type": _text(item.find("houseType")),
                "bonbun": None,
                "bubun": None,
                "build_year": _to_int(_text(item.find("buildYear"))),
                "buyer_gbn": _text(item.find("buyerGbn")),
                "cdeal_day": _text(item.find("cdealDay")),
                "cdeal_type": _text(item.find("cdealType")),
                "deal_amount": _to_amount(_text(item.find("dealAmount"))),
                "deal_day": _to_int(_text(item.find("dealDay"))),
                "deal_month": _to_int(_text(item.find("dealMonth"))),
                "deal_year": _to_int(_text(item.find("dealYear"))),
                "dealing_gbn": _text(item.find("dealingGbn")),
                "estate_agent_sgg_nm": _text(item.find("estateAgentSggNm")),
                # totalFloorAr(연면적)을 exclu_use_ar로 저장, plottageAr(대지)을 land_ar로 저장
                "exclu_use_ar": _to_float(_text(item.find("totalFloorAr"))),
                "land_ar": _to_float(_text(item.find("plottageAr"))),
                # 단독다가구는 floor 미제공
                "jibun": jibun,
                "rgst_date": _text(item.find("rgstDate")),
                "road_nm": None,
                "road_nm_bonbun": None,
                "road_nm_bubun": None,
                "road_nm_cd": None,
                "road_nm_seq": None,
                "road_nm_sgg_cd": None,
                "road_nmb_cd": None,
                "sgg_cd": sgg_cd,
                "sler_gbn": _text(item.find("slerGbn")),
                "umd_cd": None,
                "umd_nm": umd_nm,
            }
        )

    return total_count, rows


def ingest_house_month(conn, api_key, base_url, lawd_cd, yyyymm, num_of_rows, raw_xml):
    page_no = 1
    fetched_total = 0
    expected_total = None
    raw_items_count = 0

    while True:
        params = {
            "serviceKey": api_key,
            "LAWD_CD": lawd_cd,
            "DEAL_YMD": yyyymm,
            "pageNo": page_no,
            "numOfRows": num_of_rows,
        }
        response = _request_with_retry(base_url, params, timeout=30, retries=3, backoff=0.5)
        response.raise_for_status()
        xml_text = response.text

        if raw_xml == "keep":
            save_raw_xml(os.path.join("data", "raw_house"), lawd_cd, yyyymm, page_no, xml_text)

        total_count, rows = parse_house_response(xml_text)
        if expected_total is None:
            expected_total = total_count or 0

        if not rows:
            break

        raw_items_count += len(rows)

        for row in rows:
            deal_date = f"{row['deal_year']:04d}{row['deal_month']:02d}{row['deal_day']:02d}"
            is_canceled = 1 if (row.get("cdeal_type") or row.get("cdeal_day")) else 0
            upsert_house_transaction(
                conn,
                {
                    "lawd_cd": lawd_cd,
                    "deal_ym": yyyymm,
                    "deal_date": deal_date,
                    **row,
                    "is_canceled": is_canceled,
                },
            )
        conn.commit()

        fetched_total += len(rows)
        if fetched_total >= expected_total:
            break

        page_no += 1
        time.sleep(0.2)

    expected_total = expected_total or 0
    fetched_rows = count_house_month_rows(conn, lawd_cd, yyyymm)
    status, status_reason = classify_ingestion_status(expected_total, fetched_rows, raw_items_count)
    update_house_ingestion_status(
        conn, lawd_cd, yyyymm, status, expected_total, fetched_rows,
        raw_items_count, status_reason=status_reason,
    )


def ingest_house_range(conn, api_key, base_url, lawd_cd, start_yyyymm, end_yyyymm,
                       num_of_rows, raw_xml, overwrite=False):
    cur = conn.cursor()
    for yyyymm in month_range(start_yyyymm, end_yyyymm):
        if not overwrite:
            cur.execute(
                "SELECT status FROM house_ingestion_status WHERE lawd_cd = ? AND yyyymm = ?",
                (lawd_cd, yyyymm),
            )
            row = cur.fetchone()
            if row and row[0] == "success":
                continue
        try:
            ingest_house_month(conn, api_key, base_url, lawd_cd, yyyymm, num_of_rows, raw_xml)
        except Exception as exc:
            update_house_ingestion_status(
                conn, lawd_cd, yyyymm, "failed", None, None, None, str(exc), "exception",
            )
            raise
