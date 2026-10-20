@echo off
REM Paper Glance -- run every test layer.
REM
REM Starts its own uvicorn and vite on ports 8811/8812, so it never collides
REM with a dev server you already have open on 8000/5173. Shuts both down on
REM exit. Reports one verdict and a non-zero exit code on failure.
REM
REM   test.bat              everything (default)
REM   test.bat --fast       backend tests + build only, no browser, no servers
REM   test.bat --offline    skip the layers that call real upstream APIs

setlocal enabledelayedexpansion
cd /d "%~dp0"

where node >nul 2>nul
if errorlevel 1 (
  echo.
  echo   ERROR: node not found on PATH. Install Node 20.19+ or newer.
  echo.
  pause & exit /b 1
)

where python >nul 2>nul
if errorlevel 1 (
  echo.
  echo   ERROR: python not found on PATH.
  echo.
  pause & exit /b 1
)

REM Backend deps are needed by the pytest layer.
python -c "import fastapi, httpx, pytest, pytest_asyncio" >nul 2>nul
if errorlevel 1 (
  echo   Installing backend test dependencies...
  python -m pip install -r "%~dp0backend\requirements.txt"
)

REM Frontend deps are needed by the build and browser layers.
if not exist "%~dp0frontend\node_modules" (
  echo   Installing frontend dependencies...
  call npm --prefix "%~dp0frontend" install
)

echo.
node "%~dp0scripts\test.mjs" %*
set "CODE=%ERRORLEVEL%"

echo.
if "%CODE%"=="0" (
  echo   All green.
) else (
  set "MSG=%CODE% check^(s^) failed -- see the output above."
  echo   %MSG%
)
echo.
pause
exit /b %CODE%
