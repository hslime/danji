# -*- coding: utf-8 -*-
import os
import json
import sqlite3
import urllib.parse
from typing import List, Dict, Optional, Any, Tuple
import logging
from datetime import datetime

from .utils import ensure_directory


class ComplexManager:
    """아파트 단지 정보를 관리하는 클래스입니다."""
    
    def __init__(self, db_path: str):
        """
        Args:
            db_path (str): SQLite 데이터베이스 파일 경로
        """
        self.db_path = db_path
        self.complexes_table_initialized = False
        self._ensure_complexes_table()
    
    def _connect(self) -> sqlite3.Connection:
        """데이터베이스에 연결합니다."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _ensure_complexes_table(self) -> None:
        """complexes 테이블이 존재하는지 확인하고, 필요하면 생성합니다."""
        if self.complexes_table_initialized:
            return
            
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # complexes 테이블 생성
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS complexes (
                    apt_seq TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    address TEXT,
                    jibun TEXT,
                    road_address TEXT,
                    build_year INTEGER,
                    latitude REAL,
                    longitude REAL,
                    total_households INTEGER,
                    total_dong_count INTEGER,
                    use_approval_date TEXT,
                    sale_type TEXT,
                    heat_type TEXT,
                    total_parking INTEGER,
                    kapt_code TEXT,
                    lawd_cd TEXT,
                    umd_cd TEXT,
                    last_updated TEXT,
                    data_source TEXT,
                    external_links TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 인덱스 생성
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_complexes_lawd_cd ON complexes (lawd_cd)
            """)
            
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_complexes_umd_cd ON complexes (umd_cd)
            """)
            
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_complexes_build_year ON complexes (build_year)
            """)
            
            conn.commit()
            self.complexes_table_initialized = True
        finally:
            conn.close()
    
    def extract_from_transactions(self, min_transactions: int = 5) -> Dict[str, Any]:
        """트랜잭션 데이터에서 단지 정보를 추출하여 complexes 테이블에 저장합니다.
        
        Args:
            min_transactions (int): 최소 거래 건수 (이보다 적은 거래가 있는 단지는 무시)
        
        Returns:
            dict: 결과 정보
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # 단지별 정보 추출
            cursor.execute(f"""
                SELECT 
                    apt_seq,
                    apt_nm AS name,
                    sgg_cd AS lawd_cd,
                    umd_cd,
                    umd_nm,
                    jibun,
                    road_nm,
                    build_year,
                    COUNT(*) AS transaction_count,
                    MAX(deal_date) AS latest_transaction,
                    bonbun,
                    bubun,
                    road_nm_bonbun,
                    road_nm_bubun,
                    MIN(created_at) AS first_seen
                FROM transactions
                WHERE apt_seq IS NOT NULL
                GROUP BY apt_seq
                HAVING COUNT(*) >= ?
                ORDER BY COUNT(*) DESC
            """, (min_transactions,))
            
            complexes = cursor.fetchall()
            
            # 복합 주소 생성
            result = {
                "total": len(complexes),
                "inserted": 0,
                "skipped": 0,
                "updated": 0,
                "failed": 0
            }
            
            for complex in complexes:
                try:
                    # 지번 주소 생성
                    jibun_address = None
                    if complex['umd_nm'] and complex['jibun']:
                        jibun_address = f"{complex['umd_nm']} {complex['jibun']}"
                    
                    # 도로명 주소 생성
                    road_address = None
                    if complex['road_nm']:
                        bonbun = complex['road_nm_bonbun'] or ''
                        bubun = complex['road_nm_bubun'] or ''
                        if bonbun:
                            if bonbun.startswith('0'):
                                bonbun = bonbun.lstrip('0')
                            road_address = f"{complex['road_nm']} {bonbun}"
                            if bubun and bubun != '00000':
                                bubun = bubun.lstrip('0')
                                if bubun:
                                    road_address += f"-{bubun}"
                    
                    # 외부 링크 생성 (네이버 부동산 등)
                    external_links = self._generate_property_links(complex['name'], complex['umd_nm'])
                    
                    # 기존 데이터 확인
                    cursor.execute(
                        "SELECT apt_seq FROM complexes WHERE apt_seq = ?", 
                        (complex['apt_seq'],)
                    )
                    exists = cursor.fetchone() is not None
                    
                    if exists:
                        # 업데이트
                        cursor.execute(
                            """
                            UPDATE complexes 
                            SET name = ?,
                                address = ?,
                                jibun = ?,
                                road_address = ?,
                                build_year = ?,
                                lawd_cd = ?,
                                umd_cd = ?,
                                last_updated = ?,
                                external_links = ?,
                                updated_at = CURRENT_TIMESTAMP
                            WHERE apt_seq = ?
                            """,
                            (
                                complex['name'],
                                jibun_address,
                                complex['jibun'],
                                road_address,
                                complex['build_year'],
                                complex['lawd_cd'],
                                complex['umd_cd'],
                                complex['latest_transaction'],
                                external_links,
                                complex['apt_seq']
                            )
                        )
                        result["updated"] += 1
                    else:
                        # 삽입
                        cursor.execute(
                            """
                            INSERT INTO complexes 
                            (apt_seq, name, address, jibun, road_address, build_year, 
                            lawd_cd, umd_cd, last_updated, data_source, external_links)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                complex['apt_seq'],
                                complex['name'],
                                jibun_address,
                                complex['jibun'],
                                road_address,
                                complex['build_year'],
                                complex['lawd_cd'],
                                complex['umd_cd'],
                                complex['latest_transaction'],
                                "transactions",
                                external_links
                            )
                        )
                        result["inserted"] += 1
                
                except Exception as e:
                    print(f"단지 정보 처리 중 오류: {str(e)}")
                    result["failed"] += 1
            
            conn.commit()
            return result
        
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        
        finally:
            conn.close()
    
    def get_all_complexes(self, 
                         region_code: Optional[str] = None,
                         build_year_min: Optional[int] = None,
                         build_year_max: Optional[int] = None,
                         has_coords_only: bool = False,
                         limit: int = 1000) -> List[Dict[str, Any]]:
        """단지 목록을 조회합니다.
        
        Args:
            region_code (str, optional): 지역 코드 필터 (lawd_cd 또는 umd_cd)
            build_year_min (int, optional): 최소 건축년도
            build_year_max (int, optional): 최대 건축년도
            has_coords_only (bool): 좌표가 있는 단지만 조회
            limit (int): 최대 조회 건수
        
        Returns:
            list: 단지 정보 목록
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            query = "SELECT * FROM complexes WHERE 1=1"
            params = []
            
            # 필터 추가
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
            
            cursor.execute(query, params)
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def get_complex(self, apt_seq: str) -> Optional[Dict[str, Any]]:
        """특정 단지 정보를 조회합니다.
        
        Args:
            apt_seq (str): 단지 식별자
        
        Returns:
            dict: 단지 정보 또는 None
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM complexes WHERE apt_seq = ?", 
                (apt_seq,)
            )
            result = cursor.fetchone()
            
            if not result:
                return None
                
            # 단지 거래 통계 추가
            cursor.execute(
                """
                SELECT 
                    COUNT(*) AS tx_count,
                    MIN(deal_amount) AS min_price,
                    MAX(deal_amount) AS max_price,
                    AVG(deal_amount) AS avg_price,
                    MIN(deal_date) AS oldest_tx,
                    MAX(deal_date) AS latest_tx
                FROM transactions
                WHERE apt_seq = ?
                """,
                (apt_seq,)
            )
            stats = cursor.fetchone()
            
            complex_data = dict(result)
            if stats:
                complex_data.update({
                    "tx_count": stats["tx_count"],
                    "min_price": stats["min_price"],
                    "max_price": stats["max_price"],
                    "avg_price": stats["avg_price"],
                    "oldest_tx": stats["oldest_tx"],
                    "latest_tx": stats["latest_tx"]
                })
            
            return complex_data
        
        finally:
            conn.close()
    
    def search_complexes(self, query: str, limit: int = 50) -> List[Dict[str, Any]]:
        """단지명으로 검색합니다.
        
        Args:
            query (str): 검색어
            limit (int): 최대 결과 수
        
        Returns:
            list: 검색 결과 목록
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM complexes 
                WHERE name LIKE ? 
                ORDER BY name
                LIMIT ?
                """,
                (f'%{query}%', limit)
            )
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def update_complex_coordinates(self, apt_seq: str, latitude: float, longitude: float) -> Dict[str, Any]:
        """단지의 좌표 정보를 업데이트합니다.
        
        Args:
            apt_seq (str): 단지 식별자
            latitude (float): 위도
            longitude (float): 경도
        
        Returns:
            dict: 업데이트 결과
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # 단지 존재 여부 확인
            cursor.execute(
                "SELECT COUNT(*) FROM complexes WHERE apt_seq = ?", 
                (apt_seq,)
            )
            if cursor.fetchone()[0] == 0:
                return {"success": False, "error": f"단지를 찾을 수 없습니다: {apt_seq}"}
            
            # 좌표 업데이트
            cursor.execute(
                """
                UPDATE complexes 
                SET latitude = ?, longitude = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE apt_seq = ?
                """,
                (latitude, longitude, apt_seq)
            )
            
            conn.commit()
            
            return {
                "success": True, 
                "apt_seq": apt_seq, 
                "latitude": latitude, 
                "longitude": longitude
            }
        
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        
        finally:
            conn.close()
    
    def _generate_property_links(self, apt_nm: str, region_name: str) -> str:
        """아파트 단지명과 지역명을 기반으로 부동산 사이트 링크 생성"""
        
        # URL 인코딩을 위한 준비
        keyword = urllib.parse.quote(f"{apt_nm} {region_name}")
        
        links = {
            "naver": f"https://new.land.naver.com/search?keyword={keyword}",
            "zigbang": f"https://www.zigbang.com/search/apt?keyword={keyword}",
            "dabang": f"https://www.dabangapp.com/search?keyword={keyword}",
            "realtyprice": "https://www.realtyprice.kr/notice/search",
            "molit": "https://rt.molit.go.kr/"
        }
        
        # JSON 문자열로 변환하여 저장 (DB에 직접 딕셔너리 저장 불가)
        return json.dumps(links, ensure_ascii=False)
    
    def get_complex_by_name_and_region(self, name: str, region: str) -> Optional[Dict[str, Any]]:
        """단지명과 지역명으로 단지 정보를 조회합니다.
        
        Args:
            name (str): 단지명
            region (str): 지역명(동)
        
        Returns:
            dict: 단지 정보 또는 None
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # 먼저 정확한 이름 매칭 시도
            cursor.execute(
                """
                SELECT c.* 
                FROM complexes c
                JOIN transactions t ON c.apt_seq = t.apt_seq
                WHERE c.name = ? AND t.umd_nm = ?
                LIMIT 1
                """,
                (name, region)
            )
            result = cursor.fetchone()
            
            # 정확한 매칭이 없으면 부분 매칭 시도
            if not result:
                cursor.execute(
                    """
                    SELECT c.* 
                    FROM complexes c
                    JOIN transactions t ON c.apt_seq = t.apt_seq
                    WHERE c.name LIKE ? AND t.umd_nm = ?
                    LIMIT 1
                    """,
                    (f'%{name}%', region)
                )
                result = cursor.fetchone()
            
            return dict(result) if result else None
        
        finally:
            conn.close()
    
    def get_missing_coordinates_count(self) -> int:
        """좌표가 없는 단지 수를 조회합니다.
        
        Returns:
            int: 좌표가 없는 단지 수
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT COUNT(*) 
                FROM complexes 
                WHERE latitude IS NULL OR longitude IS NULL
                """
            )
            return cursor.fetchone()[0]
        
        finally:
            conn.close()
    
    def get_complexes_without_coordinates(self, limit: int = 100) -> List[Dict[str, Any]]:
        """좌표가 없는 단지 목록을 조회합니다.
        
        Args:
            limit (int): 최대 조회 건수
        
        Returns:
            list: 좌표가 없는 단지 목록
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * 
                FROM complexes 
                WHERE latitude IS NULL OR longitude IS NULL
                LIMIT ?
                """,
                (limit,)
            )
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def update_complex_external_links(self, apt_seq: str, links_dict: Dict[str, str]) -> Dict[str, Any]:
        """단지의 외부 링크 정보를 업데이트합니다.
        
        Args:
            apt_seq (str): 단지 식별자
            links_dict (dict): 링크 정보 (키: 사이트명, 값: URL)
        
        Returns:
            dict: 업데이트 결과
        """
        conn = self._connect()
        try:
            links_json = json.dumps(links_dict, ensure_ascii=False)
            
            cursor = conn.cursor()
            
            # 단지 존재 여부 확인
            cursor.execute(
                "SELECT COUNT(*) FROM complexes WHERE apt_seq = ?", 
                (apt_seq,)
            )
            if cursor.fetchone()[0] == 0:
                return {"success": False, "error": f"단지를 찾을 수 없습니다: {apt_seq}"}
            
            # 링크 업데이트
            cursor.execute(
                """
                UPDATE complexes 
                SET external_links = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE apt_seq = ?
                """,
                (links_json, apt_seq)
            )
            
            conn.commit()
            
            return {
                "success": True, 
                "apt_seq": apt_seq
            }
        
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        
        finally:
            conn.close()


def init_complexes(db_path: str, min_transactions: int = 5) -> Dict[str, Any]:
    """트랜잭션 데이터에서 단지 정보를 추출하여 초기화합니다.
    
    Args:
        db_path (str): 데이터베이스 파일 경로
        min_transactions (int): 최소 거래 건수
    
    Returns:
        dict: 초기화 결과
    """
    manager = ComplexManager(db_path)
    return manager.extract_from_transactions(min_transactions)