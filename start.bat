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

REM curl does every readiness probe below. Without it the script cannot tell
REM a live server from a dead one, so fail here instead of after two 80s waits.
where curl >nul 2>nul
if errorlevel 1 (
  echo   ERROR: curl not found on PATH.
  echo          It ships with Windows 10 1803 and newer, where it lives in
  echo          C:\Windows\System32\curl.exe.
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

REM ---------- refuse to double-start ----------
REM The waits below can only prove that something answers on the port. A stale
REM instance from an earlier session answers just as well as the one this
REM script would have started, so a second double-click used to report success
REM and then open the old build while the new backend died on "address already
REM in use". Detect the live pair before starting anything.
set "API_UP=0"
for /f "delims=" %%l in ('curl -s --max-time 3 "%API%/api/health" 2^>nul ^| findstr /c:"status"') do set "API_UP=1"
set "UI_UP=0"
REM Match the app's own mount point, not just any 200. A foreign server holding
REM 5173 must not be mistaken for a running Paper Glance.
for /f "delims=" %%l in ('curl -s --max-time 3 "%UI%/" 2^>nul ^| findstr /r "id=.root."') do set "UI_UP=1"
set "UI_PORT=0"
curl -s --max-time 3 -o NUL "%UI%/" 2>nul
if not errorlevel 1 set "UI_PORT=1"

if "!API_UP!!UI_UP!"=="11" (
  echo   Already running.  Opening %UI%
  start "" "%UI%"
  echo.
  pause
  exit /b 0
)
if "!UI_PORT!"=="1" (
  echo   ERROR: %UI% is already in use.
  echo          Close whichever window holds it -- a previous Paper Glance
  echo          run or another dev server -- then start this again.
  echo.
  pause & exit /b 1
)

if "!API_UP!"=="1" (
  echo   API already running on %API% -- reusing it.
  goto :api_ready
)

REM ---------- start backend ----------
echo   Starting API on %API% ...
start "Paper Glance API" cmd /k "cd /d "%ROOT%backend" && python -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

REM ---------- wait for the API to answer ----------
echo   Waiting for the API...
set "API_UP=0"
for /l %%i in (1,1,40) do (
  if "!API_UP!"=="0" (
    set "CODE="
    for /f %%c in ('curl -s --max-time 2 -o NUL -w "%%{http_code}" "%API%/api/health" 2^>nul') do set "CODE=%%c"
    if "!CODE!"=="200" (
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
:api_ready

REM ---------- start frontend ----------
if "%HAVE_UI%"=="1" (
  echo   Starting UI on %UI% ...
  start "Paper Glance UI" cmd /k "cd /d "%ROOT%frontend" && npm run dev"

  echo   Waiting for the UI...
  set "UI_UP=0"
  for /l %%i in (1,1,40) do (
    if "!UI_UP!"=="0" (
      set "HIT="
      for /f "delims=" %%m in ('curl -s --max-time 2 "%UI%/" 2^>nul ^| findstr /r "id=.root."') do set "HIT=1"
      if defined HIT (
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
if "%HAVE_UI%"=="1" (
  echo   Close the two console windows to stop.
) else (
  echo   Close the console window to stop.
)
echo.
pause
