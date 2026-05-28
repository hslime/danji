# -*- coding: utf-8 -*-
import os

from dotenv import load_dotenv


def load_config():
    load_dotenv()

    api_key = os.getenv("MOLIT_API_KEY")
    if not api_key:
        raise ValueError("MOLIT_API_KEY is required in .env")

    return {
        "api_key": api_key,
        "kakao_api_key": os.getenv("KAKAO_API_KEY", ""),
        "default_lawd_cd": os.getenv("DEFAULT_LAWD_CD", "11680"),
        "default_start_yyyymm": os.getenv("DEFAULT_START_YYYYMM", "202501"),
        "default_end_yyyymm": os.getenv("DEFAULT_END_YYYYMM", "202502"),
        "default_raw_xml": os.getenv("DEFAULT_RAW_XML", "drop"),
        "default_db_path": os.getenv("DEFAULT_DB_PATH", "data/apt.db"),
        "default_num_of_rows": int(os.getenv("DEFAULT_NUM_OF_ROWS", "1000")),
        "base_url": os.getenv(
            "MOLIT_BASE_URL",
            "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",
        ),
        "villa_base_url": os.getenv(
            "MOLIT_VILLA_URL",
            "https://apis.data.go.kr/1613000/RTMSDataSvcRHTrade/getRTMSDataSvcRHTrade",
        ),
        "house_base_url": os.getenv(
            "MOLIT_HOUSE_URL",
            "https://apis.data.go.kr/1613000/RTMSDataSvcSHTrade/getRTMSDataSvcSHTrade",
        ),
    }
