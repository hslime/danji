from pathlib import Path

import matplotlib

matplotlib.use("Agg")

from src.db import connect, init_schema
from src.visualize import visualize_complex_comparison, visualize_price_trend


def _insert_tx(conn, *, apt_seq, apt_nm, umd_nm, sgg_cd="11680", yyyymm="202512"):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day,
            deal_amount, exclu_use_ar, floor, apt_seq, apt_nm, sgg_cd, umd_nm, build_year, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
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
            umd_nm,
            2010,
        ),
    )
    conn.commit()


def _insert_cms(conn, *, apt_seq, yyyymm, area_bucket, tx_count, price_per_py, avg_price):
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
            avg_price,
            avg_price,
            price_per_py,
            avg_price,
            avg_price,
        ),
    )
    conn.commit()


def test_visualize_price_trend_exports_png(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    export_path = tmp_path / "trend.png"

    conn = connect(str(db_path))
    init_schema(conn)
    _insert_tx(conn, apt_seq="A1", apt_nm="단지1", umd_nm="자곡동", yyyymm="202511")
    _insert_tx(conn, apt_seq="A1", apt_nm="단지1", umd_nm="자곡동", yyyymm="202512")
    _insert_cms(conn, apt_seq="A1", yyyymm="202511", area_bucket="B84", tx_count=2, price_per_py=1000000, avg_price=100000)
    _insert_cms(conn, apt_seq="A1", yyyymm="202512", area_bucket="B84", tx_count=2, price_per_py=1100000, avg_price=110000)
    conn.close()

    result = visualize_price_trend(
        db_path=str(db_path),
        region_code="11680",
        start_yyyymm="202511",
        end_yyyymm="202512",
        export_path=str(export_path),
    )

    assert "error" not in result
    assert result["data_points"] == 2
    assert export_path.exists()


def test_visualize_complex_comparison_exports_png(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    export_path = tmp_path / "compare.png"

    conn = connect(str(db_path))
    init_schema(conn)
    _insert_tx(conn, apt_seq="A1", apt_nm="단지1", umd_nm="자곡동")
    _insert_tx(conn, apt_seq="A2", apt_nm="단지2", umd_nm="자곡동")
    _insert_cms(conn, apt_seq="A1", yyyymm="202512", area_bucket="B84", tx_count=2, price_per_py=1000000, avg_price=100000)
    _insert_cms(conn, apt_seq="A2", yyyymm="202512", area_bucket="B84", tx_count=2, price_per_py=1500000, avg_price=150000)
    conn.close()

    result = visualize_complex_comparison(
        db_path=str(db_path),
        complex_ids=["A1", "A2"],
        yyyymm="202512",
        export_path=str(export_path),
    )

    assert "error" not in result
    assert result["complex_count"] == 2
    assert export_path.exists()
