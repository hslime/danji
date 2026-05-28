@echo off
chcp 65001 > nul
echo.
echo [danji] 초기 설정을 시작합니다.
echo.

:: 1. 의존성 설치
echo [1/4] Python 패키지 설치 중...
pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] pip install 실패. Python 환경을 확인하세요.
    pause
    exit /b 1
)
echo.

:: 2. .env 설정
echo [2/4] 환경 설정 확인 중...
if not exist .env (
    copy .env.example .env > nul
    echo [생성] .env 파일을 생성했습니다.
    echo        .env 파일을 열어 MOLIT_API_KEY를 입력하세요.
) else (
    echo [스킵] .env 이미 존재합니다.
)
echo.

:: 3. 샘플 DB 복사
echo [3/4] DB 초기화 확인 중...
if not exist data\apt.db (
    if exist data\apt_sample.db (
        copy data\apt_sample.db data\apt.db > nul
        echo [생성] apt_sample.db 를 apt.db 로 복사했습니다.
    ) else (
        echo [경고] apt_sample.db 가 없습니다. data/ 폴더를 확인하세요.
    )
) else (
    echo [스킵] apt.db 이미 존재합니다.
)
echo.

:: 4. jobs 폴더 생성
echo [4/4] 필요 폴더 확인 중...
if not exist data\jobs (
    mkdir data\jobs
    echo [생성] data\jobs 폴더를 생성했습니다.
) else (
    echo [스킵] data\jobs 이미 존재합니다.
)
echo.

echo ----------------------------------------
echo 초기 설정 완료.
echo.
echo 다음 단계:
echo   1. .env 파일에 MOLIT_API_KEY 입력
echo   2. python apt_analysis.py regions init
echo   3. python apt_analysis.py regions activate 11680
echo   4. python apt_analysis.py batch-ingest
echo ----------------------------------------
echo.
pause
