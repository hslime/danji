# -*- coding: utf-8 -*-
"""
수도권 아파트 매매 실거래 분석 프로그램 실행 스크립트
"""
import sys
import platform

if __name__ == "__main__":
    # Windows에서 한글 출력을 위한 설정
    if platform.system() == "Windows":
        # UTF-8 강제 설정
        import ctypes
        kernel32 = ctypes.windll.kernel32
        kernel32.SetConsoleOutputCP(65001)
        kernel32.SetConsoleCP(65001)
        # sys.stdout.reconfigure(encoding='utf-8')  # Python 3.7+ 전용 메소드
    
    # 실제 CLI 모듈 호출
    from src.cli import main
    main()