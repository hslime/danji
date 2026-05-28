from pathlib import Path

from src.db import connect, init_schema
from src.undervalued import find_undervalued_complexes, get_recent_months


def _insert_tx(conn, *, apt_seq, apt_nm, sgg_cd, umd_cd, umd_nm, build_year, yyyymm="202501"):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day,
            deal_amount, exclu_use_ar, floor, apt_seq, apt_nm,
            sgg_cd, umd_cd, umd_nm, build_year, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            sgg_cd,
            yyyymm,
            f"{yyyymm}01",
            int(yyyymm[:4]),
            int(yyyymm[4:]),
            1,
            100000,
            84.0,
            10,
            apt_seq,
            apt_nm,
            sgg_cd,
            umd_cd,
            umd_nm,
            build_year,
        ),
    )
    conn.commit()


def _insert_cms(conn, *, apt_seq, yyyymm, area_bucket, tx_count, price_per_py, median_price):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO complex_monthly_stats (
            apt_seq, yyyymm, area_bucket, tx_count, avg_price, median_price, price_per_py, min_price, max_price
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            apt_seq,
            yyyymm,
            area_bucket,
            tx_count,
            median_price,
            median_price,
            price_per_py,
            median_price,
            median_price,
        ),
    )
    conn.commit()


def test_find_undervalued_complexes_returns_bottom_percentile(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)

    _insert_tx(conn, apt_seq="A_LOW", apt_nm="저가단지", sgg_cd="11680", umd_cd="11200", umd_nm="자곡동", build_year=2010)
    _insert_tx(conn, apt_seq="A_HIGH", apt_nm="고가단지", sgg_cd="11680", umd_cd="11200", umd_nm="자곡동", build_year=2010)

    _insert_cms(conn, apt_seq="A_LOW", yyyymm="202501", area_bucket="B84", tx_count=2, price_per_py=1000000, median_price=100000)
    _insert_cms(conn, apt_seq="A_HIGH", yyyymm="202501", area_bucket="B84", tx_count=2, price_per_py=2000000, median_price=200000)
    conn.close()

    result = find_undervalued_complexes(
        db_path=str(db_path),
        region_type="sgg",
        region_code="11680",
        area_bucket="B84",
        percentile=50,
        months=12,
        min_transactions=2,
    )

    assert len(result) == 1
    assert result[0]["apt_seq"] == "A_LOW"
    assert result[0]["percentile_rank"] <= 50


def test_get_recent_months_uses_db_distinct_months(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)

    _insert_cms(conn, apt_seq="A1", yyyymm="202503", area_bucket="B84", tx_count=2, price_per_py=1000000, median_price=100000)
    _insert_cms(conn, apt_seq="A1", yyyymm="202502", area_bucket="B84", tx_count=2, price_per_py=1100000, median_price=110000)
    _insert_cms(conn, apt_seq="A1", yyyymm="202501", area_bucket="B84", tx_count=2, price_per_py=1200000, median_price=120000)
    conn.close()

    months = get_recent_months(months=2, db_path=str(db_path))
    assert months == ["202503", "202502"]
