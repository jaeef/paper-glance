@echo off
REM Paper Glance -- one-command local start.
REM
REM Starts the FastAPI backend and the Vite dev server, waits for both to
REM answer, then opens the browser. If npm is missing it falls back to the
REM single-server mode where FastAPI serves the built frontend from dist/.

setlocal enabledelayedexpansion
cd /d "%~dp0"

set "ROOT=%~dp0"
set "API=http://127.0.0.1:8000"
set "UI=http://localhost:5173"

echo.
echo   Paper Glance
echo   ------------
echo.

REM ---------- locate tools ----------
where python >nul 2>nul
if errorlevel 1 (
  echo   ERROR: python not found on PATH.
  pause & exit /b 1
)

set "NPM="
for /f "delims=" %%i in ('where npm.cmd 2^>nul') do if not defined NPM set "NPM=%%i"
if not defined NPM for /f "delims=" %%i in ('where npm 2^>nul') do if not defined NPM set "NPM=%%i"

REM ---------- backend dependencies ----------
python -c "import fastapi, httpx" >nul 2>nul
if errorlevel 1 (
  echo   Installing backend dependencies...
  python -m pip install -r "%ROOT%backend\requirements.txt"
  if errorlevel 1 ( echo   ERROR: dependency install failed. & pause & exit /b 1 )
)

if not exist "%ROOT%backend\.env" (
  echo   NOTE: no backend\.env. Everything works without one.
  echo         Add CONTACT_EMAIL there to join upstream polite pools.
  echo.
)

REM ---------- frontend dependencies ----------
set "HAVE_UI=0"
if defined NPM (
  if not exist "%ROOT%frontend\node_modules" (
    echo   Installing frontend dependencies...
    call "%NPM%" --prefix "%ROOT%frontend" install
  )
  if exist "%ROOT%frontend\node_modules" set "HAVE_UI=1"
) else (
  echo   NOTE: npm not found on PATH.
  echo         Falling back to single-server mode on port 8000.
  echo.
)

if "%HAVE_UI%"=="0" (
  if not exist "%ROOT%frontend\dist\index.html" (
    echo   ERROR: no frontend build and no npm to make one.
    pause & exit /b 1
  )
)

REM ---------- start backend ----------
echo   Starting API on %API% ...
start "Paper Glance API" cmd /k "cd /d "%ROOT%backend" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

REM ---------- wait for the API to answer ----------
echo   Waiting for the API...
set "API_UP=0"
for /l %%i in (1,1,40) do (
  if "!API_UP!"=="0" (
    curl -s -o NUL -w "" "%API%/api/health" 2>nul
    if not errorlevel 1 (
      set "API_UP=1"
    ) else (
      ping -n 2 127.0.0.1 >nul
    )
  )
)
if "!API_UP!"=="0" (
  echo   WARNING: the API did not answer within 20s.
  echo            Check the "Paper Glance API" window for errors.
  echo.
)

REM ---------- start frontend ----------
if "%HAVE_UI%"=="1" (
  echo   Starting UI on %UI% ...
  start "Paper Glance UI" cmd /k "cd /d "%ROOT%frontend" && npm run dev"

  echo   Waiting for the UI...
  set "UI_UP=0"
  for /l %%i in (1,1,40) do (
    if "!UI_UP!"=="0" (
      curl -s -o NUL -w "" "%UI%/" 2>nul
      if not errorlevel 1 (
        set "UI_UP=1"
      ) else (
        ping -n 2 127.0.0.1 >nul
      )
    )
  )
  if "!UI_UP!"=="1" (
    echo.
    echo   Ready.  Opening %UI%
    start "" "%UI%"
  ) else (
    echo.
    echo   The dev server did not start, but the API is live.
    echo   Opening %API% instead -- it serves the built frontend.
    start "" "%API%"
  )
) else (
  echo.
  echo   Ready.  Opening %API%
  start "" "%API%"
)

echo.
echo   Close the two console windows to stop.
echo.
pause
