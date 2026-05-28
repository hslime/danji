from src.db import connect, init_schema
from src.stats import aggregate_villa_month, aggregate_house_month


def _insert_villa_tx(conn, *, bldg_id, deal_amount, exclu_use_ar, yyyymm="202501", is_canceled=0):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO villa_transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day,
            deal_amount, exclu_use_ar, floor, bldg_id, bldg_nm, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "11680", yyyymm, f"{yyyymm}01",
            int(yyyymm[:4]), int(yyyymm[4:]), 1,
            deal_amount, exclu_use_ar, 3,
            bldg_id, "테스트빌라", is_canceled,
        ),
    )
    conn.commit()


def _insert_house_tx(conn, *, bldg_id, deal_amount, exclu_use_ar, yyyymm="202501", is_canceled=0):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO house_transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day,
            deal_amount, exclu_use_ar, bldg_id, bldg_nm, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            "11680", yyyymm, f"{yyyymm}01",
            int(yyyymm[:4]), int(yyyymm[4:]), 1,
            deal_amount, exclu_use_ar,
            bldg_id, "테스트주택", is_canceled,
        ),
    )
    conn.commit()


# ── villa ──────────────────────────────────────────────────────────────────────

def test_aggregate_villa_month_area_buckets():
    conn = connect(":memory:")
    init_schema(conn)

    samples = [
        ("V-LT59", 50000, 58.99, "LT59"),
        ("V-B59",  50000, 59.00, "B59"),
        ("V-B84",  50000, 84.00, "B84"),
        ("V-B102", 50000, 102.00, "B102"),
        ("V-GT",   50000, 135.00, "GT"),
    ]
    for bldg_id, amt, ar, _ in samples:
        _insert_villa_tx(conn, bldg_id=bldg_id, deal_amount=amt, exclu_use_ar=ar)

    aggregate_villa_month(conn, "202501")

    cur = conn.cursor()
    cur.execute("SELECT bldg_id, area_bucket FROM villa_monthly_stats")
    result = {row["bldg_id"]: row["area_bucket"] for row in cur.fetchall()}

    for bldg_id, _, _, expected in samples:
        assert result[bldg_id] == expected


def test_aggregate_villa_month_excludes_canceled_and_computes_median():
    conn = connect(":memory:")
    init_schema(conn)

    _insert_villa_tx(conn, bldg_id="V-CANCEL", deal_amount=100000, exclu_use_ar=84.0, is_canceled=0)
    _insert_villa_tx(conn, bldg_id="V-CANCEL", deal_amount=900000, exclu_use_ar=84.0, is_canceled=1)

    _insert_villa_tx(conn, bldg_id="V-MEDIAN", deal_amount=100000, exclu_use_ar=84.0)
    _insert_villa_tx(conn, bldg_id="V-MEDIAN", deal_amount=300000, exclu_use_ar=84.0)

    aggregate_villa_month(conn, "202501")

    cur = conn.cursor()
    cur.execute(
        "SELECT tx_count, avg_price, median_price FROM villa_monthly_stats"
        " WHERE bldg_id = 'V-CANCEL' AND yyyymm = '202501' AND area_bucket = 'B84'"
    )
    row = cur.fetchone()
    assert row["tx_count"] == 1
    assert row["avg_price"] == 100000
    assert row["median_price"] == 100000

    cur.execute(
        "SELECT tx_count, median_price FROM villa_monthly_stats"
        " WHERE bldg_id = 'V-MEDIAN' AND yyyymm = '202501' AND area_bucket = 'B84'"
    )
    row = cur.fetchone()
    assert row["tx_count"] == 2
    assert row["median_price"] == 200000


def test_aggregate_villa_month_upsert():
    conn = connect(":memory:")
    init_schema(conn)

    _insert_villa_tx(conn, bldg_id="V-UP", deal_amount=100000, exclu_use_ar=59.0)
    aggregate_villa_month(conn, "202501")

    _insert_villa_tx(conn, bldg_id="V-UP", deal_amount=200000, exclu_use_ar=59.0)
    aggregate_villa_month(conn, "202501")

    cur = conn.cursor()
    cur.execute(
        "SELECT tx_count, avg_price FROM villa_monthly_stats"
        " WHERE bldg_id = 'V-UP' AND yyyymm = '202501' AND area_bucket = 'B59'"
    )
    row = cur.fetchone()
    assert row["tx_count"] == 2
    assert row["avg_price"] == 150000


# ── house ──────────────────────────────────────────────────────────────────────

def test_aggregate_house_month_area_buckets():
    conn = connect(":memory:")
    init_schema(conn)

    samples = [
        ("H-LT59", 80000, 58.00, "LT59"),
        ("H-B59",  80000, 70.00, "B59"),
        ("H-B84",  80000, 90.00, "B84"),
        ("H-B102", 80000, 110.00, "B102"),
        ("H-GT",   80000, 140.00, "GT"),
    ]
    for bldg_id, amt, ar, _ in samples:
        _insert_house_tx(conn, bldg_id=bldg_id, deal_amount=amt, exclu_use_ar=ar)

    aggregate_house_month(conn, "202501")

    cur = conn.cursor()
    cur.execute("SELECT bldg_id, area_bucket FROM house_monthly_stats")
    result = {row["bldg_id"]: row["area_bucket"] for row in cur.fetchall()}

    for bldg_id, _, _, expected in samples:
        assert result[bldg_id] == expected


def test_aggregate_house_month_excludes_canceled():
    conn = connect(":memory:")
    init_schema(conn)

    _insert_house_tx(conn, bldg_id="H-CANCEL", deal_amount=100000, exclu_use_ar=84.0, is_canceled=0)
    _insert_house_tx(conn, bldg_id="H-CANCEL", deal_amount=999999, exclu_use_ar=84.0, is_canceled=1)

    aggregate_house_month(conn, "202501")

    cur = conn.cursor()
    cur.execute(
        "SELECT tx_count, avg_price FROM house_monthly_stats"
        " WHERE bldg_id = 'H-CANCEL' AND yyyymm = '202501' AND area_bucket = 'B84'"
    )
    row = cur.fetchone()
    assert row["tx_count"] == 1
    assert row["avg_price"] == 100000
