import json
from pathlib import Path

from src.complexes import ComplexManager, init_complexes
from src.db import connect, init_schema


def _insert_tx(
    conn,
    *,
    apt_seq,
    apt_nm,
    yyyymm="202501",
    umd_nm="자곡동",
    road_nm="테스트로",
    road_nm_bonbun="00100",
):
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO transactions (
            lawd_cd, deal_ym, deal_date, deal_year, deal_month, deal_day,
            deal_amount, exclu_use_ar, floor, apt_seq, apt_nm,
            sgg_cd, umd_cd, umd_nm, jibun,
            bonbun, bubun, road_nm, road_nm_bonbun, road_nm_bubun, build_year, is_canceled
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
        """,
        (
            "11680",
            yyyymm,
            f"{yyyymm}01",
            int(yyyymm[:4]),
            int(yyyymm[4:]),
            1,
            150000,
            84.0,
            10,
            apt_seq,
            apt_nm,
            "11680",
            "11200",
            umd_nm,
            "123",
            "0123",
            "0000",
            road_nm,
            road_nm_bonbun,
            "00000",
            2012,
        ),
    )
    conn.commit()


def test_init_complexes_extracts_from_transactions(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)

    _insert_tx(conn, apt_seq="11680-1", apt_nm="테스트1")
    _insert_tx(conn, apt_seq="11680-1", apt_nm="테스트1", yyyymm="202502")
    _insert_tx(conn, apt_seq="11680-2", apt_nm="테스트2")
    conn.close()

    result = init_complexes(str(db_path), min_transactions=2)
    assert result["total"] == 1
    assert result["inserted"] == 1

    manager = ComplexManager(str(db_path))
    complex_data = manager.get_complex("11680-1")
    assert complex_data is not None
    assert complex_data["name"] == "테스트1"
    assert complex_data["tx_count"] == 2


def test_complex_manager_updates_coordinates_and_links(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    conn = connect(str(db_path))
    init_schema(conn)
    _insert_tx(conn, apt_seq="11680-3", apt_nm="테스트3")
    _insert_tx(conn, apt_seq="11680-3", apt_nm="테스트3", yyyymm="202502")
    conn.close()

    init_complexes(str(db_path), min_transactions=2)
    manager = ComplexManager(str(db_path))

    coord_result = manager.update_complex_coordinates("11680-3", 37.1234, 127.5678)
    assert coord_result["success"] is True

    links_result = manager.update_complex_external_links(
        "11680-3",
        {"naver": "https://example.com/naver"},
    )
    assert links_result["success"] is True

    updated = manager.get_complex("11680-3")
    assert updated["latitude"] == 37.1234
    assert updated["longitude"] == 127.5678
    assert json.loads(updated["external_links"])["naver"] == "https://example.com/naver"
