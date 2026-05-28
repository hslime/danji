from pathlib import Path
from types import SimpleNamespace

from src.db import connect, init_schema
from src.ingest import classify_ingestion_status, _request_with_retry, ingest_month, ingest_range, parse_response


def _item_xml(
    apt_seq,
    deal_amount,
    deal_day="1",
    deal_month="1",
    deal_year="2025",
    exclu_use_ar="84.99",
    floor="10",
    cdeal_type="",
    cdeal_day="",
):
    return f"""
    <item>
        <aptSeq>{apt_seq}</aptSeq>
        <aptNm>APT-{apt_seq}</aptNm>
        <aptDong>101</aptDong>
        <bonbun>0001</bonbun>
        <bubun>0000</bubun>
        <buildYear>2010</buildYear>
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
        <floor>{floor}</floor>
        <jibun>1</jibun>
        <landCd>1</landCd>
        <landLeaseholdGbn>N</landLeaseholdGbn>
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


def _response_xml(total_count, items_xml):
    return f"""
    <response>
      <header>
        <resultCode>000</resultCode>
        <resultMsg>OK</resultMsg>
      </header>
      <body>
        <items>
          {items_xml}
        </items>
        <numOfRows>1000</numOfRows>
        <pageNo>1</pageNo>
        <totalCount>{total_count}</totalCount>
      </body>
    </response>
    """


def test_parse_response_extracts_core_fields():
    xml = _response_xml(
        1,
        _item_xml(
            apt_seq="11680-1",
            deal_amount="180,000",
            cdeal_type="",
            cdeal_day="",
        ),
    )
    total_count, rows = parse_response(xml)

    assert total_count == 1
    assert len(rows) == 1
    assert rows[0]["apt_seq"] == "11680-1"
    assert rows[0]["deal_amount"] == 180000
    assert rows[0]["exclu_use_ar"] == 84.99
    assert rows[0]["sgg_cd"] == "11680"
    assert rows[0]["umd_cd"] == "11200"


def test_parse_response_with_real_api_fixture():
    fixture_path = Path(__file__).parent / "fixtures" / "molit_api_response_sample.xml"
    xml = fixture_path.read_text(encoding="utf-8")

    total_count, rows = parse_response(xml)

    assert total_count == 1
    assert len(rows) == 1
    assert rows[0]["apt_seq"] == "11680-20"
    assert rows[0]["apt_nm"] == "미성2차"
    assert rows[0]["deal_amount"] == 530000
    assert rows[0]["exclu_use_ar"] == 140.9
    assert rows[0]["umd_cd"] == "11000"


def test_ingest_month_marks_success_when_unique_rows_less_than_total(monkeypatch):
    conn = connect(":memory:")
    init_schema(conn)

    # 동일 거래 2건이 내려오면 UNIQUE 기준으로는 1건만 저장된다.
    xml_page = _response_xml(
        2,
        _item_xml("11680-100", "100,000") + _item_xml("11680-100", "100,000"),
    )

    def fake_request(base_url, params, timeout=30, retries=3, backoff=0.5):
        return SimpleNamespace(
            text=xml_page,
            raise_for_status=lambda: None,
        )

    monkeypatch.setattr("src.ingest._request_with_retry", fake_request)
    monkeypatch.setattr("src.ingest.time.sleep", lambda *_: None)

    ingest_month(
        conn=conn,
        api_key="dummy",
        base_url="https://example.com",
        lawd_cd="11680",
        yyyymm="202501",
        num_of_rows=1000,
        raw_xml="drop",
    )

    cur = conn.cursor()
    cur.execute(
        "SELECT status, status_reason, expected_total, fetched_rows, raw_items_count "
        "FROM ingestion_month_status WHERE lawd_cd=? AND yyyymm=?",
        ("11680", "202501"),
    )
    row = cur.fetchone()

    assert row["status"] == "success"
    assert row["status_reason"] == "deduplicated_unique_conflict"
    assert row["expected_total"] == 2
    assert row["fetched_rows"] == 1
    assert row["raw_items_count"] == 2


def test_ingest_month_marks_partial_when_raw_items_shortfall(monkeypatch):
    conn = connect(":memory:")
    init_schema(conn)

    first_page = _response_xml(
        3,
        _item_xml("11680-201", "110,000") + _item_xml("11680-202", "120,000"),
    )
    second_page_empty = _response_xml(3, "")

    calls = {"count": 0}

    def fake_request(base_url, params, timeout=30, retries=3, backoff=0.5):
        calls["count"] += 1
        xml = first_page if calls["count"] == 1 else second_page_empty
        return SimpleNamespace(
            text=xml,
            raise_for_status=lambda: None,
        )

    monkeypatch.setattr("src.ingest._request_with_retry", fake_request)
    monkeypatch.setattr("src.ingest.time.sleep", lambda *_: None)

    ingest_month(
        conn=conn,
        api_key="dummy",
        base_url="https://example.com",
        lawd_cd="11680",
        yyyymm="202501",
        num_of_rows=1000,
        raw_xml="drop",
    )

    cur = conn.cursor()
    cur.execute(
        "SELECT status, status_reason, expected_total, fetched_rows, raw_items_count "
        "FROM ingestion_month_status WHERE lawd_cd=? AND yyyymm=?",
        ("11680", "202501"),
    )
    row = cur.fetchone()

    assert row["status"] == "partial"
    assert row["status_reason"] == "raw_items_shortfall"
    assert row["expected_total"] == 3
    assert row["fetched_rows"] == 2
    assert row["raw_items_count"] == 2


def test_classify_ingestion_status_handles_core_cases():
    assert classify_ingestion_status(0, 0, 0) == ("success", "no_data")
    assert classify_ingestion_status(2, 2, 2) == ("success", "full_match")
    assert classify_ingestion_status(2, 1, 2) == ("success", "deduplicated_unique_conflict")
    assert classify_ingestion_status(3, 3, 2) == ("success", "db_rows_complete")
    assert classify_ingestion_status(3, 2, 2) == ("partial", "raw_items_shortfall")


def test_request_with_retry_succeeds_after_transient_failures(monkeypatch):
    calls = {"count": 0}
    sleep_calls = []

    class DummyExc(Exception):
        pass

    def fake_get(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] < 3:
            import requests

            raise requests.RequestException("temporary error")
        return SimpleNamespace(status_code=200, text="ok")

    monkeypatch.setattr("src.ingest.requests.get", fake_get)
    monkeypatch.setattr("src.ingest.time.sleep", lambda sec: sleep_calls.append(sec))

    response = _request_with_retry(
        base_url="https://example.com",
        params={"a": "b"},
        retries=3,
        backoff=0.5,
    )

    assert response.status_code == 200
    assert calls["count"] == 3
    assert sleep_calls == [0.5, 1.0]


def test_ingest_range_records_failed_status_and_reraises(monkeypatch):
    conn = connect(":memory:")
    init_schema(conn)
    recorded = []

    def fake_ingest_month(*args, **kwargs):
        raise RuntimeError("boom")

    def fake_update_status(
        conn_,
        lawd_cd,
        yyyymm,
        status,
        expected_total,
        fetched_rows,
        raw_items_count,
        error_msg,
        status_reason,
    ):
        recorded.append(
            {
                "lawd_cd": lawd_cd,
                "yyyymm": yyyymm,
                "status": status,
                "expected_total": expected_total,
                "fetched_rows": fetched_rows,
                "raw_items_count": raw_items_count,
                "error_msg": error_msg,
                "status_reason": status_reason,
            }
        )

    monkeypatch.setattr("src.ingest.ingest_month", fake_ingest_month)
    monkeypatch.setattr("src.ingest.update_ingestion_status", fake_update_status)

    try:
        ingest_range(
            conn=conn,
            api_key="dummy",
            base_url="https://example.com",
            lawd_cd="11680",
            start_yyyymm="202501",
            end_yyyymm="202501",
            num_of_rows=1000,
            raw_xml="drop",
        )
        assert False, "ingest_range should re-raise exception"
    except RuntimeError as exc:
        assert str(exc) == "boom"

    assert len(recorded) == 1
    assert recorded[0]["status"] == "failed"
    assert recorded[0]["lawd_cd"] == "11680"
    assert recorded[0]["yyyymm"] == "202501"
    assert recorded[0]["expected_total"] is None
    assert recorded[0]["fetched_rows"] is None
    assert recorded[0]["raw_items_count"] is None
    assert "boom" in recorded[0]["error_msg"]
    assert recorded[0]["status_reason"] == "exception"
