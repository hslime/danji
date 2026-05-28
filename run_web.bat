@echo off
setlocal

cd /d "%~dp0"

set "HOST=%~1"
if "%HOST%"=="" set "HOST=127.0.0.1"

set "PORT=%~2"
if "%PORT%"=="" set "PORT=8000"

set "AUTO_INIT=%~3"
if "%AUTO_INIT%"=="" set "AUTO_INIT=1"

set "INIT_MIN_TX=%~4"
if "%INIT_MIN_TX%"=="" set "INIT_MIN_TX=5"

set "INIT_ARGS="
if "%AUTO_INIT%"=="1" set "INIT_ARGS=--init-complexes-if-empty --init-complexes-min-transactions %INIT_MIN_TX%"

set "OPEN_BROWSER=%~5"
if "%OPEN_BROWSER%"=="" set "OPEN_BROWSER=1"

set "BROWSER_ARGS="
if "%OPEN_BROWSER%"=="0" set "BROWSER_ARGS=--no-open-browser"

echo [INFO] Starting APT web finder on http://%HOST%:%PORT%
python scripts\run_web.py --host %HOST% --port %PORT% --db-path data\apt.db --reports-dir reports --job-logs-dir data\jobs %INIT_ARGS% %BROWSER_ARGS%

if errorlevel 1 (
  echo.
  echo [ERROR] Web server exited with code %errorlevel%.
  pause
)

endlocal
