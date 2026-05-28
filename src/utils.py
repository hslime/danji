# -*- coding: utf-8 -*-
import os
import sys
import locale
import platform
from typing import Optional


def setup_console_encoding():
    """콘솔 출력을 위한 인코딩 환경을 설정합니다.
    Windows에서 한글 출력 문제를 해결합니다.
    """
    system = platform.system()
    
    if system == "Windows":
        # Windows에서 한글 콘솔 출력을 위한 설정
        import ctypes
        
        # CP949(MS949) 대신 UTF-8을 사용하도록 설정
        # 코드 페이지 65001은 UTF-8을 의미
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleOutputCP(65001)
        kernel32.SetConsoleCP(65001)
        
        # sys.stdout의 인코딩 확인 및 설정
        if sys.stdout.encoding != 'utf-8':
            # Python 3.7+에서는 reconfigure() 사용 가능하지만
            # 하위 호환성을 위해 다른 방식 사용
            # sys.stdout.reconfigure(encoding='utf-8')
            pass  # Windows에서는 SetConsoleOutputCP로 설정됨
    
    # 현재 로케일 정보 출력 (디버깅용)
    current_locale = locale.getlocale()
    current_encoding = sys.stdout.encoding
    
    return {
        "system": system,
        "locale": current_locale,
        "encoding": current_encoding
    }


def ensure_directory(path: str) -> None:
    """디렉토리가 존재하는지 확인하고 없으면 생성합니다."""
    if not os.path.exists(path):
        os.makedirs(path, exist_ok=True)


def format_number(value: float, decimal_places: int = 1) -> str:
    """숫자를 천 단위 구분자가 있는 형식으로 포맷팅합니다."""
    if value is None:
        return "N/A"
    
    format_str = f"{{:,.{decimal_places}f}}"
    return format_str.format(value)


def format_price_man(value: Optional[float]) -> str:
    """가격을 만원 단위로 포맷팅합니다."""
    if value is None:
        return "N/A"
    
    return f"{value/10000:.1f}"


def get_area_bucket_label(bucket: str) -> str:
    """면적 버킷 레이블을 반환합니다."""
    labels = {
        'LT59': '59㎡ 미만',
        'B59': '59㎡ 이상 84㎡ 미만',
        'B84': '84㎡ 이상 102㎡ 미만',
        'B102': '102㎡ 이상 135㎡ 미만',
        'GT': '135㎡ 이상'
    }
    return labels.get(bucket, bucket)