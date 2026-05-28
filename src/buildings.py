# -*- coding: utf-8 -*-
import sqlite3
from typing import Any, Dict, List, Optional


class BuildingManager:
    """연립다세대 또는 단독다가구 건물 마스터를 관리하는 클래스."""

    # property_type → (tx_table, bldg_table, id_col, name_col)
    _META = {
        "villa": ("villa_transactions", "villa_buildings", "bldg_id", "bldg_nm"),
        "house": ("house_transactions", "house_buildings", "bldg_id", "bldg_nm"),
    }

    def __init__(self, db_path: str, property_type: str):
        if property_type not in self._META:
            raise ValueError(f"property_type must be 'villa' or 'house', got '{property_type}'")
        self.db_path = db_path
        self.property_type = property_type
        self._tx_table, self._bldg_table, self._id_col, self._nm_col = self._META[property_type]

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def extract_from_transactions(self, min_transactions: int = 3) -> Dict[str, Any]:
        """거래 테이블에서 건물 마스터를 추출하여 buildings 테이블에 저장한다."""
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT
                    bldg_id,
                    bldg_nm AS name,
                    house_type,
                    sgg_cd AS lawd_cd,
                    umd_cd,
                    umd_nm,
                    jibun,
                    road_nm,
                    road_nm_bonbun,
                    road_nm_bubun,
                    build_year,
                    COUNT(*) AS tx_count,
                    MAX(deal_date) AS latest_tx
                FROM {self._tx_table}
                WHERE bldg_id IS NOT NULL
                GROUP BY bldg_id
                HAVING COUNT(*) >= ?
                ORDER BY COUNT(*) DESC
                """,
                (min_transactions,),
            )
            buildings = cur.fetchall()

            result = {"total": len(buildings), "inserted": 0, "updated": 0, "failed": 0}

            for b in buildings:
                try:
                    jibun_address = None
                    if b["umd_nm"] and b["jibun"]:
                        jibun_address = f"{b['umd_nm']} {b['jibun']}"

                    road_address = None
                    if b["road_nm"]:
                        bonbun = (b["road_nm_bonbun"] or "").lstrip("0") or ""
                        bubun = (b["road_nm_bubun"] or "").lstrip("0") or ""
                        if bonbun:
                            road_address = f"{b['road_nm']} {bonbun}"
                            if bubun and bubun != "0":
                                road_address += f"-{bubun}"

                    cur.execute(
                        f"SELECT bldg_id FROM {self._bldg_table} WHERE bldg_id = ?",
                        (b["bldg_id"],),
                    )
                    exists = cur.fetchone() is not None

                    if exists:
                        cur.execute(
                            f"""
                            UPDATE {self._bldg_table}
                            SET name = ?, house_type = ?, address = ?, jibun = ?,
                                road_address = ?, build_year = ?, lawd_cd = ?, umd_cd = ?,
                                last_updated = ?, updated_at = CURRENT_TIMESTAMP
                            WHERE bldg_id = ?
                            """,
                            (
                                b["name"], b["house_type"], jibun_address, b["jibun"],
                                road_address, b["build_year"], b["lawd_cd"], b["umd_cd"],
                                b["latest_tx"], b["bldg_id"],
                            ),
                        )
                        result["updated"] += 1
                    else:
                        cur.execute(
                            f"""
                            INSERT INTO {self._bldg_table}
                            (bldg_id, name, house_type, address, jibun, road_address,
                             build_year, lawd_cd, umd_cd, last_updated)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                b["bldg_id"], b["name"], b["house_type"], jibun_address,
                                b["jibun"], road_address, b["build_year"],
                                b["lawd_cd"], b["umd_cd"], b["latest_tx"],
                            ),
                        )
                        result["inserted"] += 1

                except Exception as e:
                    print(f"건물 정보 처리 중 오류: {e}")
                    result["failed"] += 1

            conn.commit()
            return result
        except Exception as e:
            conn.rollback()
            return {"total": 0, "inserted": 0, "updated": 0, "failed": 0, "error": str(e)}
        finally:
            conn.close()

    def get_all(
        self,
        region_code: Optional[str] = None,
        build_year_min: Optional[int] = None,
        build_year_max: Optional[int] = None,
        has_coords_only: bool = False,
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            query = f"SELECT * FROM {self._bldg_table} WHERE 1=1"
            params: list = []

            if region_code:
                if len(region_code) == 5:
                    query += " AND lawd_cd = ?"
                else:
                    query += " AND umd_cd = ?"
                params.append(region_code)
            if build_year_min:
                query += " AND build_year >= ?"
                params.append(build_year_min)
            if build_year_max:
                query += " AND build_year <= ?"
                params.append(build_year_max)
            if has_coords_only:
                query += " AND latitude IS NOT NULL AND longitude IS NOT NULL"

            query += " ORDER BY name LIMIT ?"
            params.append(limit)

            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def search(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT * FROM {self._bldg_table} WHERE name LIKE ? ORDER BY name LIMIT ?",
                (f"%{query}%", limit),
            )
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def get(self, bldg_id: str) -> Optional[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT * FROM {self._bldg_table} WHERE bldg_id = ?", (bldg_id,)
            )
            row = cur.fetchone()
            if not row:
                return None
            result = dict(row)

            cur.execute(
                f"""
                SELECT COUNT(*) AS tx_count,
                       MIN(deal_amount) AS min_price, MAX(deal_amount) AS max_price,
                       AVG(deal_amount) AS avg_price,
                       MIN(deal_date) AS oldest_tx, MAX(deal_date) AS latest_tx
                FROM {self._tx_table} WHERE bldg_id = ?
                """,
                (bldg_id,),
            )
            stats = cur.fetchone()
            if stats:
                result.update(dict(stats))
            return result
        finally:
            conn.close()

    def update_coordinates(
        self, bldg_id: str, latitude: float, longitude: float
    ) -> Dict[str, Any]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT COUNT(*) FROM {self._bldg_table} WHERE bldg_id = ?", (bldg_id,)
            )
            if cur.fetchone()[0] == 0:
                return {"success": False, "error": f"건물을 찾을 수 없습니다: {bldg_id}"}
            cur.execute(
                f"""
                UPDATE {self._bldg_table}
                SET latitude = ?, longitude = ?, updated_at = CURRENT_TIMESTAMP
                WHERE bldg_id = ?
                """,
                (latitude, longitude, bldg_id),
            )
            conn.commit()
            return {"success": True, "bldg_id": bldg_id, "latitude": latitude, "longitude": longitude}
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        finally:
            conn.close()

    def get_without_coordinates(self, limit: int = 100) -> List[Dict[str, Any]]:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"""
                SELECT * FROM {self._bldg_table}
                WHERE latitude IS NULL OR longitude IS NULL
                LIMIT ?
                """,
                (limit,),
            )
            return [dict(r) for r in cur.fetchall()]
        finally:
            conn.close()

    def count_without_coordinates(self) -> int:
        conn = self._connect()
        try:
            cur = conn.cursor()
            cur.execute(
                f"SELECT COUNT(*) FROM {self._bldg_table} WHERE latitude IS NULL OR longitude IS NULL"
            )
            return cur.fetchone()[0]
        finally:
            conn.close()


def init_buildings(db_path: str, property_type: str, min_transactions: int = 3) -> Dict[str, Any]:
    return BuildingManager(db_path, property_type).extract_from_transactions(min_transactions)
