# -*- coding: utf-8 -*-
import os
import csv
import sqlite3
from typing import List, Dict, Optional, Tuple, Any

from .utils import ensure_directory


class RegionManager:
    """지역 정보를 관리하는 클래스입니다."""
    
    def __init__(self, db_path: str):
        """
        Args:
            db_path (str): SQLite 데이터베이스 파일 경로
        """
        self.db_path = db_path
        self.regions_table_initialized = False
        self._ensure_regions_table()
    
    def _connect(self) -> sqlite3.Connection:
        """데이터베이스에 연결합니다."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn
    
    def _ensure_regions_table(self) -> None:
        """regions 테이블이 존재하는지 확인하고, 필요하면 생성합니다."""
        if self.regions_table_initialized:
            return
            
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # regions 테이블 생성
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS regions (
                    lawd_cd TEXT PRIMARY KEY,
                    region_name TEXT NOT NULL,
                    region_type TEXT NOT NULL DEFAULT 'UNKNOWN',
                    parent_code TEXT,
                    is_active INTEGER DEFAULT 0,
                    description TEXT,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
            """)
            
            # 인덱스 생성
            cursor.execute("""
                CREATE INDEX IF NOT EXISTS idx_regions_is_active ON regions (is_active)
            """)
            
            conn.commit()
            self.regions_table_initialized = True
        finally:
            conn.close()
    
    def import_regions_csv(self, csv_path: str, overwrite: bool = False) -> Dict[str, Any]:
        """CSV 파일에서 지역 정보를 가져와 데이터베이스에 저장합니다.
        
        Args:
            csv_path (str): CSV 파일 경로
            overwrite (bool): 기존 데이터 덮어쓰기 여부
        
        Returns:
            dict: 가져오기 결과 정보
        """
        if not os.path.exists(csv_path):
            return {"success": False, "error": f"CSV 파일을 찾을 수 없습니다: {csv_path}"}
        
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # 기존 데이터 삭제 (overwrite가 True인 경우)
            if overwrite:
                cursor.execute("DELETE FROM regions")
            
            # CSV 파일 읽기
            imported_count = 0
            skipped_count = 0
            
            with open(csv_path, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                
                for row in reader:
                    # 중복 체크
                    cursor.execute(
                        "SELECT COUNT(*) FROM regions WHERE lawd_cd = ?", 
                        (row['lawd_cd'],)
                    )
                    exists = cursor.fetchone()[0] > 0
                    
                    if exists and not overwrite:
                        skipped_count += 1
                        continue
                    
                    # 지역 정보 삽입
                    cursor.execute(
                        """
                        INSERT OR REPLACE INTO regions 
                        (lawd_cd, region_name, region_type, parent_code)
                        VALUES (?, ?, ?, ?)
                        """,
                        (
                            row['lawd_cd'],
                            row['region_name'],
                            row['region_type'],
                            row['parent_code'] if 'parent_code' in row else None
                        )
                    )
                    imported_count += 1
            
            conn.commit()
            
            return {
                "success": True,
                "imported_count": imported_count,
                "skipped_count": skipped_count
            }
        
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        
        finally:
            conn.close()
    
    def get_all_regions(self, region_type: Optional[str] = None) -> List[Dict[str, Any]]:
        """모든 지역 정보를 조회합니다.
        
        Args:
            region_type (str, optional): 지역 유형 필터 (CITY, DISTRICT 등)
        
        Returns:
            list: 지역 정보 목록
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            query = "SELECT * FROM regions"
            params = []
            
            if region_type:
                query += " WHERE region_type = ?"
                params.append(region_type)
                
            query += " ORDER BY region_name"
            
            cursor.execute(query, params)
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def get_active_regions(self) -> List[Dict[str, Any]]:
        """활성화된 지역 목록을 조회합니다.
        
        Returns:
            list: 활성화된 지역 정보 목록
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM regions WHERE is_active = 1 ORDER BY region_name"
            )
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def set_active_status(self, lawd_cd: str, is_active: bool) -> Dict[str, Any]:
        """지역의 활성화 상태를 변경합니다.
        
        Args:
            lawd_cd (str): 법정동 코드
            is_active (bool): 활성화 여부
        
        Returns:
            dict: 결과 정보
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # 지역 존재 여부 확인
            cursor.execute(
                "SELECT COUNT(*) FROM regions WHERE lawd_cd = ?", 
                (lawd_cd,)
            )
            if cursor.fetchone()[0] == 0:
                return {"success": False, "error": f"지역 코드를 찾을 수 없습니다: {lawd_cd}"}
            
            # 활성화 상태 변경
            cursor.execute(
                """
                UPDATE regions 
                SET is_active = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE lawd_cd = ?
                """,
                (1 if is_active else 0, lawd_cd)
            )
            
            conn.commit()
            
            return {"success": True, "lawd_cd": lawd_cd, "is_active": is_active}
        
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        
        finally:
            conn.close()
    
    def get_region(self, lawd_cd: str) -> Optional[Dict[str, Any]]:
        """특정 지역 정보를 조회합니다.
        
        Args:
            lawd_cd (str): 법정동 코드
        
        Returns:
            dict: 지역 정보 또는 None
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM regions WHERE lawd_cd = ?", 
                (lawd_cd,)
            )
            result = cursor.fetchone()
            
            return dict(result) if result else None
        
        finally:
            conn.close()
    
    def search_regions(self, query: str) -> List[Dict[str, Any]]:
        """지역명으로 지역을 검색합니다.
        
        Args:
            query (str): 검색어
        
        Returns:
            list: 검색 결과 목록
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT * FROM regions WHERE region_name LIKE ? ORDER BY region_name",
                (f'%{query}%',)
            )
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def get_regions_by_parent(self, parent_code: str) -> List[Dict[str, Any]]:
        """상위 지역 코드로 하위 지역 목록을 조회합니다.
        
        Args:
            parent_code (str): 상위 지역 코드
        
        Returns:
            list: 하위 지역 정보 목록
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT * FROM regions 
                WHERE parent_code = ? 
                ORDER BY region_name
                """,
                (parent_code,)
            )
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def get_data_status(self) -> List[Dict[str, Any]]:
        """지역별 데이터 수집 현황을 조회합니다.
        
        Returns:
            list: 지역별 데이터 현황 정보
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            cursor.execute(
                """
                SELECT 
                    r.lawd_cd,
                    r.region_name,
                    r.is_active,
                    COUNT(DISTINCT ims.yyyymm) AS collected_months,
                    MIN(ims.yyyymm) AS oldest_month,
                    MAX(ims.yyyymm) AS latest_month,
                    SUM(CASE WHEN ims.status = 'success' THEN 1 ELSE 0 END) AS success_count,
                    SUM(CASE WHEN ims.status = 'partial' THEN 1 ELSE 0 END) AS partial_count,
                    SUM(CASE WHEN ims.status = 'failed' THEN 1 ELSE 0 END) AS failed_count,
                    SUM(ims.fetched_rows) AS total_transactions
                FROM regions r
                LEFT JOIN ingestion_month_status ims ON r.lawd_cd = ims.lawd_cd
                GROUP BY r.lawd_cd
                ORDER BY r.region_name
                """
            )
            results = cursor.fetchall()
            
            return [dict(row) for row in results]
        
        finally:
            conn.close()
    
    def bulk_set_active_status(self, lawd_cd_list: List[str], is_active: bool) -> Dict[str, Any]:
        """여러 지역의 활성화 상태를 한 번에 변경합니다.
        
        Args:
            lawd_cd_list (list): 법정동 코드 리스트
            is_active (bool): 활성화 여부
        
        Returns:
            dict: 결과 정보
        """
        if not lawd_cd_list:
            return {"success": False, "error": "지역 코드가 제공되지 않았습니다."}
        
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # 코드 리스트를 문자열로 변환
            code_params = ','.join(['?'] * len(lawd_cd_list))
            
            # 활성화 상태 변경
            cursor.execute(
                f"""
                UPDATE regions 
                SET is_active = ?, updated_at = CURRENT_TIMESTAMP 
                WHERE lawd_cd IN ({code_params})
                """,
                [1 if is_active else 0] + lawd_cd_list
            )
            
            conn.commit()
            
            return {
                "success": True, 
                "affected_count": cursor.rowcount, 
                "is_active": is_active
            }
        
        except Exception as e:
            conn.rollback()
            return {"success": False, "error": str(e)}
        
        finally:
            conn.close()
    
    def get_city_districts(self) -> Dict[str, List[Dict[str, Any]]]:
        """시/도별 구/군 정보를 조회합니다.
        
        Returns:
            dict: 시/도를 키로, 해당 시/도의 구/군 목록을 값으로 하는 사전
        """
        conn = self._connect()
        try:
            cursor = conn.cursor()
            
            # 시/도(CITY) 조회
            cursor.execute(
                "SELECT * FROM regions WHERE region_type = 'CITY' ORDER BY region_name"
            )
            cities = cursor.fetchall()
            
            result = {}
            
            # 각 시/도별 구/군 목록 조회
            for city in cities:
                city_code = city['lawd_cd']
                city_name = city['region_name']
                
                cursor.execute(
                    """
                    SELECT * FROM regions 
                    WHERE parent_code = ? 
                    ORDER BY region_name
                    """,
                    (city_code,)
                )
                districts = cursor.fetchall()
                
                result[city_name] = [dict(district) for district in districts]
            
            return result
        
        finally:
            conn.close()


def init_region_data(db_path: str, csv_path: str, overwrite: bool = False) -> Dict[str, Any]:
    """지역 데이터를 초기화합니다.
    
    Args:
        db_path (str): 데이터베이스 파일 경로
        csv_path (str): CSV 파일 경로
        overwrite (bool): 기존 regions 데이터를 덮어쓸지 여부
    
    Returns:
        dict: 초기화 결과 정보
    """
    manager = RegionManager(db_path)
    result = manager.import_regions_csv(csv_path, overwrite=overwrite)
    
    # 강남구(11680)를 기본 활성화
    if result['success']:
        manager.set_active_status('11680', True)
    
    return result
