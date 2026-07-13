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

REM --open-path: page to auto-open on startup. Default = full feature hub (operations console).
REM   To open the map browse page instead, pass /map as the 6th argument.
set "OPEN_PATH=%~6"
if "%OPEN_PATH%"=="" set "OPEN_PATH=/settings/operations"

echo [INFO] Starting APT web finder on http://%HOST%:%PORT%  (open: %OPEN_PATH%)
python scripts\run_web.py --host %HOST% --port %PORT% --db-path data\apt.db --reports-dir reports --job-logs-dir data\jobs --open-path %OPEN_PATH% %INIT_ARGS% %BROWSER_ARGS%

if errorlevel 1 (
  echo.
  echo [ERROR] Web server exited with code %errorlevel%.
  pause
)

endlocal