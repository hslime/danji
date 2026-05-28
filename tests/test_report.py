from pathlib import Path

from src.db import connect, init_schema
from src.report import detect_outliers, generate_monthly_report


def _insert_tx(conn, *, apt_seq, apt_nm, umd_nm, sgg_cd="11680", yyyymm="202501"):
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


def test_generate_monthly_report_exports_file(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    export_path = tmp_path / "reports" / "202501.txt"

    conn = connect(str(db_path))
    init_schema(conn)
    _insert_tx(conn, apt_seq="A1", apt_nm="단지1", umd_nm="자곡동")
    _insert_tx(conn, apt_seq="A2", apt_nm="단지2", umd_nm="자곡동")
    _insert_cms(conn, apt_seq="A1", yyyymm="202501", area_bucket="B84", tx_count=2, price_per_py=1000000, avg_price=100000)
    _insert_cms(conn, apt_seq="A2", yyyymm="202501", area_bucket="B84", tx_count=2, price_per_py=2000000, avg_price=200000)
    conn.close()

    result = generate_monthly_report(
        db_path=str(db_path),
        yyyymm="202501",
        region_code="11680",
        top_n=1,
        export_path=str(export_path),
    )

    assert result["yyyymm"] == "202501"
    assert result["complex_count"] == 2
    assert export_path.exists()
    assert "월별 집계 검증 리포트" in export_path.read_text(encoding="utf-8")


def test_detect_outliers_finds_extreme_value(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)

    # 동일 면적 버킷에 5개 이상 데이터가 있어야 탐지 로직이 동작한다.
    prices = [1000000, 1050000, 980000, 1020000, 3000000]
    for idx, price in enumerate(prices, start=1):
        apt_seq = f"A{idx}"
        _insert_tx(conn, apt_seq=apt_seq, apt_nm=f"단지{idx}", umd_nm="자곡동")
        _insert_cms(
            conn,
            apt_seq=apt_seq,
            yyyymm="202501",
            area_bucket="B84",
            tx_count=2,
            price_per_py=price,
            avg_price=100000 + idx,
        )
    conn.close()

    result = detect_outliers(
        db_path=str(db_path),
        yyyymm="202501",
        region_code="11680",
        z_score_threshold=1.5,
    )

    assert result["total_complexes"] == 5
    assert result["outlier_count"] >= 1
