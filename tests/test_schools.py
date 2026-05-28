import csv
import importlib
from pathlib import Path

db_mod = importlib.import_module("src.db")
complexes_mod = importlib.import_module("src.complexes")
schools_mod = importlib.import_module("src.schools")

connect = db_mod.connect
init_schema = db_mod.init_schema
ComplexManager = complexes_mod.ComplexManager
import_schools_csv = schools_mod.import_schools_csv
rebuild_complex_nearest_school = schools_mod.rebuild_complex_nearest_school
get_school_status = schools_mod.get_school_status
normalize_school_level = schools_mod.normalize_school_level
build_internal_school_rows_from_csv_text = schools_mod._build_internal_school_rows_from_csv_text
merge_school_rows = schools_mod._merge_school_rows
sync_public_school_csv_multi = schools_mod.sync_public_school_csv_multi
geocode_school_rows = schools_mod.geocode_school_rows
geocode_kakao_keyword = schools_mod._geocode_kakao_keyword


def _write_schools_csv(path: Path) -> None:
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "school_id",
                "school_name",
                "school_level",
                "student_count",
                "class_count",
                "latitude",
                "longitude",
            ],
        )
        writer.writeheader()
        writer.writerow(
            {
                "school_id": "sch-1",
                "school_name": "역삼초",
                "school_level": "초",
                "student_count": "420",
                "class_count": "18",
                "latitude": "37.4955",
                "longitude": "127.0330",
            }
        )
        writer.writerow(
            {
                "school_id": "sch-2",
                "school_name": "역삼중",
                "school_level": "중학교",
                "student_count": "610",
                "class_count": "24",
                "latitude": "37.4990",
                "longitude": "127.0400",
            }
        )


def test_import_and_rebuild_nearest_school(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "schools.csv"
    _write_schools_csv(csv_path)

    ComplexManager(str(db_path))
    conn = connect(str(db_path))
    init_schema(conn)
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO complexes (
            apt_seq, name, latitude, longitude, lawd_cd, umd_cd
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        ("apt-1", "테스트단지", 37.4979, 127.0360, "11680", "11680101"),
    )
    conn.commit()
    conn.close()

    imported = import_schools_csv(str(db_path), str(csv_path))
    assert imported["success"] is True
    assert imported["total"] == 2

    rebuilt = rebuild_complex_nearest_school(str(db_path))
    assert rebuilt["success"] is True
    assert rebuilt["processed"] == 1
    assert rebuilt["upserted"] == 1

    conn = connect(str(db_path))
    row = conn.execute(
        "SELECT school_name, school_level, student_count, distance_m FROM complex_nearest_school WHERE apt_seq = ?",
        ("apt-1",),
    ).fetchone()
    conn.close()

    assert row is not None
    assert row["school_name"] in {"역삼초", "역삼중"}
    assert row["distance_m"] > 0


def test_school_status_counts(tmp_path: Path):
    db_path = tmp_path / "apt.db"
    csv_path = tmp_path / "schools.csv"
    _write_schools_csv(csv_path)

    ComplexManager(str(db_path))
    conn = connect(str(db_path))
    init_schema(conn)
    conn.close()

    import_schools_csv(str(db_path), str(csv_path))
    status = get_school_status(str(db_path))

    assert status["success"] is True
    assert status["schools"] == 2
    assert status["mapped_complexes"] == 0


def test_normalize_school_level_common_values():
    assert normalize_school_level("초") == "초등학교"
    assert normalize_school_level("middle") == "중학교"
    assert normalize_school_level("고등학교") == "고등학교"


def test_build_internal_school_rows_from_korean_csv_headers():
    csv_text = (
        "구분,학교명,학생수,주소,위도,경도\n"
        "초등학교,테스트초,120,서울 강남구 역삼동,37.5001,127.0361\n"
        "중학교,좌표없음중,300,서울 강남구 역삼동,,127.0400\n"
    )

    built = build_internal_school_rows_from_csv_text(csv_text)
    assert built["read_count"] == 2
    assert built["skipped_count"] == 1
    assert len(built["rows"]) == 1

    row = built["rows"][0]
    assert row["school_name"] == "테스트초"
    assert row["school_level"] == "초등학교"
    assert row["student_count"] == "120"
    assert row["latitude"] == "37.5001"
    assert row["longitude"] == "127.0361"


def test_build_internal_school_rows_infers_level_and_address_variant_key():
    csv_text = (
        "학교명,주 소,학생수,위도,경도\n"
        "테스트고등학교,경기 구리시 테스트로 1,510,37.6011,127.1411\n"
    )

    built = build_internal_school_rows_from_csv_text(csv_text)
    assert built["read_count"] == 1
    assert built["skipped_count"] == 0
    assert len(built["rows"]) == 1

    row = built["rows"][0]
    assert row["school_level"] == "고등학교"
    assert row["address"] == "경기 구리시 테스트로 1"


def test_build_internal_school_rows_supports_gg_schema_counts():
    csv_text = (
        "학교구분,학교명,학교주소,남학생수,여학생수,1학년학급수,2학년학급수,위도,경도\n"
        "초등학교,테스트초,경기 성남시 테스트로 2,123,111,3,4,37.4011,127.1011\n"
    )

    built = build_internal_school_rows_from_csv_text(csv_text)
    assert built["read_count"] == 1
    assert built["skipped_count"] == 0
    assert len(built["rows"]) == 1

    row = built["rows"][0]
    assert row["school_level"] == "초등학교"
    assert row["student_count"] == "234"
    assert row["class_count"] == "7"
    assert row["address"] == "경기 성남시 테스트로 2"


def test_build_internal_school_rows_allows_missing_coordinates_when_requested():
    csv_text = (
        "구분,학교명,학생수,주소\n"
        "중학교,좌표보완중,300,서울 동대문구 테스트길 1\n"
    )

    built = build_internal_school_rows_from_csv_text(csv_text, require_coordinates=False)
    assert built["read_count"] == 1
    assert built["skipped_count"] == 0
    assert len(built["rows"]) == 1
    assert built["rows"][0]["latitude"] == ""
    assert built["rows"][0]["longitude"] == ""


def test_merge_school_rows_deduplicates_across_sources():
    group_a = [
        {
            "school_id": "s-1",
            "school_name": "A초",
            "school_level": "초등학교",
            "student_count": "100",
            "class_count": "5",
            "address": "addr-a",
            "latitude": "37.5",
            "longitude": "127.0",
        },
        {
            "school_id": "s-2",
            "school_name": "B초",
            "school_level": "초등학교",
            "student_count": "120",
            "class_count": "6",
            "address": "addr-b",
            "latitude": "37.6",
            "longitude": "127.1",
        },
    ]
    group_b = [
        {
            "school_id": "s-2",
            "school_name": "B초-중복",
            "school_level": "초등학교",
            "student_count": "130",
            "class_count": "7",
            "address": "addr-b2",
            "latitude": "37.61",
            "longitude": "127.11",
        },
        {
            "school_id": "s-3",
            "school_name": "C중",
            "school_level": "중학교",
            "student_count": "300",
            "class_count": "11",
            "address": "addr-c",
            "latitude": "37.7",
            "longitude": "127.2",
        },
    ]

    merged = merge_school_rows([group_a, group_b])

    assert merged["duplicate_count"] == 1
    assert len(merged["rows"]) == 3

    by_id = {row["school_id"]: row for row in merged["rows"]}
    assert by_id["s-2"]["school_name"] == "B초"


def test_sync_public_school_csv_multi_with_local_sources(tmp_path: Path):
    src1 = tmp_path / "src1.csv"
    src2 = tmp_path / "src2.csv"
    out = tmp_path / "schools_merged.csv"

    src1.write_text(
        "구분,학교명,학생수,주소,위도,경도\n"
        "초등학교,테스트초,120,서울 강남구 역삼동,37.5001,127.0361\n",
        encoding="utf-8",
    )
    src2.write_text(
        "구분,학교명,학생수,주소,위도,경도\n"
        "중학교,테스트중,340,서울 강남구 대치동,37.5011,127.0381\n"
        "초등학교,테스트초,120,서울 강남구 역삼동,37.5001,127.0361\n",
        encoding="utf-8",
    )

    result = sync_public_school_csv_multi(
        output_csv_path=str(out),
        source_urls=[src1.as_uri(), src2.as_uri()],
        data_go_ids=[],
    )

    assert result["success"] is True
    assert result["read_count"] == 3
    assert result["written_count"] == 2
    assert result["duplicate_count"] == 1
    assert len(result["sources"]) == 2

    content = out.read_text(encoding="utf-8")
    assert "테스트초" in content
    assert "테스트중" in content


def test_geocode_school_rows_fills_missing_coordinates(monkeypatch):
    geocoding_mod = importlib.import_module("src.geocoding")

    class _FakeGeocoder:
        def __init__(self, api_key: str, api_type: str = "kakao"):
            self.api_key = api_key
            self.api_type = api_type

        def geocode_address(self, address: str):
            if "성공" in address:
                return {"success": True, "latitude": 37.51, "longitude": 127.01}
            return {"success": False, "error": "not found"}

    monkeypatch.setattr(geocoding_mod, "GeocodingService", _FakeGeocoder)

    rows = [
        {
            "school_id": "s-1",
            "school_name": "성공학교",
            "school_level": "중학교",
            "student_count": "300",
            "class_count": "10",
            "address": "서울 성공로 1",
            "latitude": "",
            "longitude": "",
        },
        {
            "school_id": "s-2",
            "school_name": "주소없음학교",
            "school_level": "중학교",
            "student_count": "250",
            "class_count": "9",
            "address": "",
            "latitude": "",
            "longitude": "",
        },
        {
            "school_id": "s-3",
            "school_name": "기존좌표학교",
            "school_level": "초등학교",
            "student_count": "200",
            "class_count": "8",
            "address": "서울 기존로 3",
            "latitude": "37.5",
            "longitude": "127.0",
        },
    ]

    result = geocode_school_rows(rows=rows, api_key="dummy", delay_sec=0.0)
    assert result["attempted"] == 1
    assert result["geocoded"] == 1
    assert result["failed"] == 0
    assert result["skipped_no_address"] == 1
    assert result["skipped_existing"] == 1

    updated = result["rows"]
    assert updated[0]["latitude"] == "37.51"
    assert updated[0]["longitude"] == "127.01"


def test_geocode_school_rows_uses_fallback_queries(monkeypatch):
    geocoding_mod = importlib.import_module("src.geocoding")

    class _FallbackFakeGeocoder:
        def __init__(self, api_key: str, api_type: str = "kakao"):
            self.api_key = api_key
            self.api_type = api_type

        def geocode_address(self, address: str):
            if address == "성공학교":
                return {"success": True, "latitude": 37.61, "longitude": 127.21}
            return {"success": False, "error": "no hit"}

    monkeypatch.setattr(geocoding_mod, "GeocodingService", _FallbackFakeGeocoder)

    rows = [
        {
            "school_id": "s-fallback",
            "school_name": "성공학교",
            "school_level": "초등학교",
            "student_count": "123",
            "class_count": "6",
            "address": "존재하지않는주소 123",
            "latitude": "",
            "longitude": "",
        }
    ]

    result = geocode_school_rows(rows=rows, api_key="dummy", delay_sec=0.0)
    assert result["attempted"] == 1
    assert result["geocoded"] == 1
    assert result["failed"] == 0
    assert result["rows"][0]["latitude"] == "37.61"
    assert result["rows"][0]["longitude"] == "127.21"


def test_geocode_kakao_keyword_selects_best_match(monkeypatch):
    class _FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {
                "documents": [
                    {
                        "place_name": "서울 테스트카페",
                        "category_name": "음식점 > 카페",
                        "x": "127.1001",
                        "y": "37.5001",
                    },
                    {
                        "place_name": "서울테스트초등학교",
                        "category_name": "교육,학문 > 학교 > 초등학교",
                        "x": "127.2002",
                        "y": "37.6002",
                    },
                ]
            }

    monkeypatch.setattr(schools_mod.requests, "get", lambda *args, **kwargs: _FakeResponse())

    result = geocode_kakao_keyword("서울 테스트초등학교", api_key="dummy")
    assert result["success"] is True
    assert result["latitude"] == 37.6002
    assert result["longitude"] == 127.2002
