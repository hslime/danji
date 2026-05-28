# -*- coding: utf-8 -*-
import os
import time
import json
import urllib.request
import urllib.parse
from typing import Dict, Any, Optional, Tuple, List

from .complexes import ComplexManager


class GeocodingService:
    """지오코딩 서비스를 제공하는 클래스입니다."""
    
    def __init__(self, api_key: str, api_type: str = "kakao"):
        """
        Args:
            api_key (str): 지오코딩 API 키
            api_type (str): API 타입 ("kakao" 또는 "naver")
        """
        self.api_key = api_key
        self.api_type = api_type
        
        # API별 URL 및 헤더 설정
        if api_type == "kakao":
            self.api_url = "https://dapi.kakao.com/v2/local/search/address.json"
            self.headers = {"Authorization": f"KakaoAK {api_key}"}
        elif api_type == "naver":
            self.api_url = "https://naveropenapi.apigw.ntruss.com/map-geocode/v2/geocode"
            self.headers = {
                "X-NCP-APIGW-API-KEY-ID": api_key,
                "X-NCP-APIGW-API-KEY": api_key  # 실제로는 별도의 시크릿 키가 필요함
            }
        else:
            raise ValueError(f"지원하지 않는 API 타입입니다: {api_type}")
    
    def geocode_address(self, address: str) -> Dict[str, Any]:
        """주소를 지오코딩하여 좌표를 반환합니다.
        
        Args:
            address (str): 지오코딩할 주소
        
        Returns:
            dict: 지오코딩 결과 (성공 시 latitude, longitude 포함)
        """
        if not address:
            return {"success": False, "error": "주소가 제공되지 않았습니다."}
        
        # URL 인코딩
        encoded_address = urllib.parse.quote(address)
        
        try:
            if self.api_type == "kakao":
                return self._geocode_kakao(encoded_address)
            elif self.api_type == "naver":
                return self._geocode_naver(encoded_address)
            else:
                return {"success": False, "error": f"지원하지 않는 API 타입입니다: {self.api_type}"}
        
        except Exception as e:
            return {"success": False, "error": f"지오코딩 중 오류 발생: {str(e)}"}
    
    def _geocode_kakao(self, encoded_address: str) -> Dict[str, Any]:
        """카카오 API로 지오코딩합니다."""
        url = f"{self.api_url}?query={encoded_address}"
        
        # API 요청 설정
        request = urllib.request.Request(url, headers=self.headers)
        
        # API 호출 및 응답 파싱
        with urllib.request.urlopen(request) as response:
            response_body = response.read().decode('utf-8')
            response_data = json.loads(response_body)
            
            # 결과 확인
            if response_data.get("meta", {}).get("total_count", 0) > 0:
                # 첫 번째 결과 사용
                first_result = response_data["documents"][0]
                
                # 좌표 추출
                latitude = float(first_result["y"])
                longitude = float(first_result["x"])
                
                return {
                    "success": True,
                    "latitude": latitude,
                    "longitude": longitude,
                    "address": first_result.get("address_name"),
                    "address_type": first_result.get("address_type"),
                    "source": "kakao"
                }
            else:
                return {"success": False, "error": "주소를 찾을 수 없습니다."}
    
    def _geocode_naver(self, encoded_address: str) -> Dict[str, Any]:
        """네이버 API로 지오코딩합니다."""
        url = f"{self.api_url}?query={encoded_address}"
        
        # API 요청 설정
        request = urllib.request.Request(url, headers=self.headers)
        
        # API 호출 및 응답 파싱
        with urllib.request.urlopen(request) as response:
            response_body = response.read().decode('utf-8')
            response_data = json.loads(response_body)
            
            # 결과 확인
            if response_data.get("status") == "OK" and response_data.get("meta", {}).get("count", 0) > 0:
                # 첫 번째 결과 사용
                first_result = response_data["addresses"][0]
                
                # 좌표 추출
                latitude = float(first_result["y"])
                longitude = float(first_result["x"])
                
                return {
                    "success": True,
                    "latitude": latitude,
                    "longitude": longitude,
                    "address": first_result.get("roadAddress") or first_result.get("jibunAddress"),
                    "source": "naver"
                }
            else:
                return {"success": False, "error": "주소를 찾을 수 없습니다."}


def batch_geocode_complexes(db_path: str, api_key: str, api_type: str = "kakao", 
                            limit: int = 50, delay: float = 1.0) -> Dict[str, Any]:
    """단지 정보를 일괄적으로 지오코딩합니다.
    
    Args:
        db_path (str): 데이터베이스 파일 경로
        api_key (str): 지오코딩 API 키
        api_type (str): API 타입 ("kakao" 또는 "naver")
        limit (int): 처리할 최대 단지 수
        delay (float): API 요청 간 지연 시간(초)
    
    Returns:
        dict: 지오코딩 결과
    """
    # 지오코딩 서비스 및 단지 매니저 초기화
    geocoder = GeocodingService(api_key, api_type)
    manager = ComplexManager(db_path)
    
    # 좌표가 없는 단지 조회
    complexes = manager.get_complexes_without_coordinates(limit)
    
    results = {
        "total": len(complexes),
        "success": 0,
        "failed": 0,
        "skipped": 0,
        "details": []
    }
    
    for complex in complexes:
        apt_seq = complex["apt_seq"]
        
        # 주소 결정 (도로명 주소 우선, 없으면 지번 주소 사용)
        address = None
        if complex.get("road_address"):
            address = complex["road_address"]
        elif complex.get("address"):
            address = complex["address"]
        
        # 주소가 없으면 스킵
        if not address:
            results["skipped"] += 1
            results["details"].append({
                "apt_seq": apt_seq,
                "name": complex.get("name"),
                "status": "skipped",
                "reason": "주소 정보가 없습니다."
            })
            continue
        
        # 지오코딩 실행
        print(f"지오코딩: {complex.get('name')} ({address})")
        geocode_result = geocoder.geocode_address(address)
        
        if geocode_result["success"]:
            # 단지 좌표 업데이트
            update_result = manager.update_complex_coordinates(
                apt_seq, 
                geocode_result["latitude"], 
                geocode_result["longitude"]
            )
            
            if update_result["success"]:
                results["success"] += 1
                results["details"].append({
                    "apt_seq": apt_seq,
                    "name": complex.get("name"),
                    "status": "success",
                    "latitude": geocode_result["latitude"],
                    "longitude": geocode_result["longitude"]
                })
            else:
                results["failed"] += 1
                results["details"].append({
                    "apt_seq": apt_seq,
                    "name": complex.get("name"),
                    "status": "failed",
                    "reason": update_result.get("error", "알 수 없는 오류")
                })
        else:
            results["failed"] += 1
            results["details"].append({
                "apt_seq": apt_seq,
                "name": complex.get("name"),
                "status": "failed",
                "reason": geocode_result.get("error", "지오코딩 실패")
            })
        
        # API 요청 제한 방지를 위한 지연
        time.sleep(delay)
    
    return results