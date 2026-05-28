from src.db import connect, init_schema
from src.stats import aggregate_month


def _insert_tx(conn, *, apt_seq, deal_amount, exclu_use_ar, yyyymm="202501", is_canceled=0):
    deal_day = 1
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day,
            deal_amount, exclu_use_ar, floor, apt_seq, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "11680",
            yyyymm,
            f"{yyyymm}{deal_day:02d}",
            int(yyyymm[:4]),
            int(yyyymm[4:]),
            deal_day,
            deal_amount,
            exclu_use_ar,
            10,
            apt_seq,
            is_canceled,
        ),
    )
    conn.commit()


def test_aggregate_month_area_bucket_boundaries():
    conn = connect(":memory:")
    init_schema(conn)

    samples = [
        ("A1", 100000, 58.99, "LT59"),
        ("A2", 100000, 59.00, "B59"),
        ("A3", 100000, 83.99, "B59"),
        ("A4", 100000, 84.00, "B84"),
        ("A5", 100000, 101.99, "B84"),
        ("A6", 100000, 102.00, "B102"),
        ("A7", 100000, 134.99, "B102"),
        ("A8", 100000, 135.00, "GT"),
    ]
    for apt_seq, deal_amount, area, _ in samples:
        _insert_tx(conn, apt_seq=apt_seq, deal_amount=deal_amount, exclu_use_ar=area)

    aggregate_month(conn, "202501")

    cur = conn.cursor()
    cur.execute("SELECT apt_seq, area_bucket FROM complex_monthly_stats")
    result = {row["apt_seq"]: row["area_bucket"] for row in cur.fetchall()}

    for apt_seq, _, _, expected_bucket in samples:
        assert result[apt_seq] == expected_bucket


def test_aggregate_month_excludes_canceled_and_computes_even_median():
    conn = connect(":memory:")
    init_schema(conn)

    # 취소 건은 집계에서 제외되어야 한다.
    _insert_tx(conn, apt_seq="CANCEL", deal_amount=100000, exclu_use_ar=84.0, is_canceled=0)
    _insert_tx(conn, apt_seq="CANCEL", deal_amount=900000, exclu_use_ar=84.0, is_canceled=1)

    # 짝수 개수 중위값 확인: (100000 + 300000) / 2 = 200000
    _insert_tx(conn, apt_seq="MEDIAN", deal_amount=100000, exclu_use_ar=84.0)
    _insert_tx(conn, apt_seq="MEDIAN", deal_amount=300000, exclu_use_ar=84.0)

    aggregate_month(conn, "202501")

    cur = conn.cursor()
    cur.execute(
        """
        SELECT tx_count, avg_price, median_price
        FROM complex_monthly_stats
        WHERE apt_seq = 'CANCEL' AND yyyymm = '202501' AND area_bucket = 'B84'
        """
    )
    cancel_row = cur.fetchone()
    assert cancel_row["tx_count"] == 1
    assert cancel_row["avg_price"] == 100000
    assert cancel_row["median_price"] == 100000

    cur.execute(
        """
        SELECT tx_count, median_price
        FROM complex_monthly_stats
        WHERE apt_seq = 'MEDIAN' AND yyyymm = '202501' AND area_bucket = 'B84'
        """
    )
    median_row = cur.fetchone()
    assert median_row["tx_count"] == 2
    assert median_row["median_price"] == 200000
