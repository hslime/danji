from types import SimpleNamespace

from src.db import connect, init_schema
from src.ingest import (
    make_building_id,
    parse_villa_response,
    parse_house_response,
    ingest_villa_month,
    ingest_house_month,
)


# ── 공통 헬퍼 ──────────────────────────────────────────────────────────────

def _villa_item_xml(bldg_nm, deal_amount, deal_day="1", deal_month="1", deal_year="2025",
                    exclu_use_ar="59.99", floor="3", house_type="다세대주택",
                    cdeal_type="", cdeal_day=""):
    return f"""
    <item>
        <mhouseNm>{bldg_nm}</mhouseNm>
        <houseType>{house_type}</houseType>
        <bonbun>0001</bonbun>
        <bubun>0000</bubun>
        <buildYear>2005</buildYear>
        <buyerGbn>개인</buyerGbn>
        <cdealDay>{cdeal_day}</cdealDay>
        <cdealType>{cdeal_type}</cdealType>
        <dealAmount>{deal_amount}</dealAmount>
        <dealDay>{deal_day}</dealDay>
        <dealMonth>{deal_month}</dealMonth>
        <dealYear>{deal_year}</dealYear>
        <dealingGbn>중개거래</dealingGbn>
        <estateAgentSggNm>서울 강남구</estateAgentSggNm>
        <excluUseAr>{exclu_use_ar}</excluUseAr>
        <landAr>20.00</landAr>
        <floor>{floor}</floor>
        <jibun>10</jibun>
        <rgstDate>25.01.01</rgstDate>
        <roadNm>테스트로</roadNm>
        <roadNmBonbun>00001</roadNmBonbun>
        <roadNmBubun>00000</roadNmBubun>
        <roadNmCd>1234567</roadNmCd>
        <roadNmSeq>01</roadNmSeq>
        <roadNmSggCd>11680</roadNmSggCd>
        <roadNmbCd>0</roadNmbCd>
        <sggCd>11680</sggCd>
        <slerGbn>개인</slerGbn>
        <umdCd>11200</umdCd>
        <umdNm>자곡동</umdNm>
    </item>
    """


def _house_item_xml(umd_nm, deal_amount, deal_day="1", deal_month="1", deal_year="2025",
                    total_floor_ar="84.00", house_type="단독주택",
                    cdeal_type="", cdeal_day=""):
    # 실제 SHTrade API 구조: hoNm/excluUseAr/landAr 없음, totalFloorAr+plottageAr 사용
    return f"""
    <item>
        <houseType>{house_type}</houseType>
        <buildYear>1998</buildYear>
        <buyerGbn>개인</buyerGbn>
        <cdealDay>{cdeal_day}</cdealDay>
        <cdealType>{cdeal_type}</cdealType>
        <dealAmount>{deal_amount}</dealAmount>
        <dealDay>{deal_day}</dealDay>
        <dealMonth>{deal_month}</dealMonth>
        <dealYear>{deal_year}</dealYear>
        <dealingGbn>직거래</dealingGbn>
        <estateAgentSggNm></estateAgentSggNm>
        <totalFloorAr>{total_floor_ar}</totalFloorAr>
        <plottageAr>155.90</plottageAr>
        <jibun>20</jibun>
        <sggCd>11680</sggCd>
        <slerGbn>개인</slerGbn>
        <umdNm>{umd_nm}</umdNm>
    </item>
    """


def _response_xml(total_count, items_xml):
    return f"""
    <response>
      <header><resultCode>000</resultCode><resultMsg>OK</resultMsg></header>
      <body>
        <items>{items_xml}</items>
        <numOfRows>1000</numOfRows>
        <pageNo>1</pageNo>
        <totalCount>{total_count}</totalCount>
      </body>
    </response>
    """


# ── make_building_id ───────────────────────────────────────────────────────

def test_make_building_id_produces_stable_id():
    id1 = make_building_id("11680", "11200", "행복빌라", "10", "V")
    id2 = make_building_id("11680", "11200", "행복빌라", "10", "V")
    assert id1 == id2
    assert id1.endswith("-V-" + id1.split("-V-")[-1])
    assert len(id1.split("-V-")[-1]) == 8  # MD5 8자리


def test_make_building_id_different_for_different_inputs():
    id_v = make_building_id("11680", "11200", "행복빌라", "10", "V")
    id_h = make_building_id("11680", "11200", "행복빌라", "10", "H")
    id_diff_jibun = make_building_id("11680", "11200", "행복빌라", "11", "V")
    assert id_v != id_h
    assert id_v != id_diff_jibun


# ── parse_villa_response ───────────────────────────────────────────────────

def test_parse_villa_response_extracts_core_fields():
    xml = _response_xml(1, _villa_item_xml("행복빌라", "50,000"))
    total, rows = parse_villa_response(xml)

    assert total == 1
    assert len(rows) == 1
    r = rows[0]
    assert r["bldg_nm"] == "행복빌라"
    assert r["deal_amount"] == 50000
    assert r["exclu_use_ar"] == 59.99
    assert r["land_ar"] == 20.0
    assert r["floor"] == 3
    assert r["house_type"] == "다세대주택"
    assert r["sgg_cd"] == "11680"
    assert r["bldg_id"].endswith("-V-" + r["bldg_id"].split("-V-")[-1])


def test_parse_villa_response_no_data():
    xml = _response_xml(0, "")
    total, rows = parse_villa_response(xml)
    assert total == 0
    assert rows == []


# ── parse_house_response ───────────────────────────────────────────────────

def test_parse_house_response_no_floor():
    xml = _response_xml(1, _house_item_xml("자곡동", "80,000"))
    total, rows = parse_house_response(xml)

    assert total == 1
    r = rows[0]
    # bldg_nm은 umdNm+jibun 조합
    assert "자곡동" in r["bldg_nm"]
    assert r["deal_amount"] == 80000
    assert r["house_type"] == "단독주택"
    assert "floor" not in r  # house 파서는 floor 미포함
    # totalFloorAr → exclu_use_ar, plottageAr → land_ar
    assert r["exclu_use_ar"] == 84.0
    assert r["land_ar"] == 155.9
    assert r["bldg_id"].endswith("-H-" + r["bldg_id"].split("-H-")[-1])


# ── ingest_villa_month ─────────────────────────────────────────────────────

def test_ingest_villa_month_success(monkeypatch):
    conn = connect(":memory:")
    init_schema(conn)

    xml = _response_xml(1, _villa_item_xml("행복빌라", "50,000"))

    monkeypatch.setattr(
        "src.ingest._request_with_retry",
        lambda *a, **kw: SimpleNamespace(text=xml, raise_for_status=lambda: None),
    )
    monkeypatch.setattr("src.ingest.time.sleep", lambda *_: None)

    ingest_villa_month(conn, "dummy", "https://example.com", "11680", "202501", 1000, "drop")

    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM villa_transactions")
    assert cur.fetchone()[0] == 1

    cur.execute("SELECT status FROM villa_ingestion_status WHERE lawd_cd='11680' AND yyyymm='202501'")
    assert cur.fetchone()[0] == "success"


def test_ingest_villa_month_dedup(monkeypatch):
    conn = connect(":memory:")
    init_schema(conn)

    # 동일 거래 2건 → UNIQUE 충돌로 1건만 저장
    xml = _response_xml(2, _villa_item_xml("빌라A", "60,000") * 2)

    monkeypatch.setattr(
        "src.ingest._request_with_retry",
        lambda *a, **kw: SimpleNamespace(text=xml, raise_for_status=lambda: None),
    )
    monkeypatch.setattr("src.ingest.time.sleep", lambda *_: None)

    ingest_villa_month(conn, "dummy", "https://example.com", "11680", "202501", 1000, "drop")

    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM villa_transactions")
    assert cur.fetchone()[0] == 1

    cur.execute(
        "SELECT status_reason FROM villa_ingestion_status WHERE lawd_cd='11680' AND yyyymm='202501'"
    )
    assert cur.fetchone()[0] == "deduplicated_unique_conflict"


# ── ingest_house_month ─────────────────────────────────────────────────────

def test_ingest_house_month_success(monkeypatch):
    conn = connect(":memory:")
    init_schema(conn)

    xml = _response_xml(1, _house_item_xml("자곡동", "100,000"))

    monkeypatch.setattr(
        "src.ingest._request_with_retry",
        lambda *a, **kw: SimpleNamespace(text=xml, raise_for_status=lambda: None),
    )
    monkeypatch.setattr("src.ingest.time.sleep", lambda *_: None)

    ingest_house_month(conn, "dummy", "https://example.com", "11680", "202501", 1000, "drop")

    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM house_transactions")
    assert cur.fetchone()[0] == 1

    cur.execute("SELECT status FROM house_ingestion_status WHERE lawd_cd='11680' AND yyyymm='202501'")
    assert cur.fetchone()[0] == "success"
