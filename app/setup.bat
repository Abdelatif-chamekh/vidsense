@echo off
REM VidSense by AlgerixLabs - one-click setup for Windows.
REM Installs Python and ffmpeg with winget if they are missing, then the app, then starts it in Edge.
setlocal EnableExtensions
cd /d "%~dp0"
title VidSense setup
set "LOG=%~dp0setup.log"
echo VidSense setup started %DATE% %TIME% > "%LOG%"

echo.
echo  VidSense setup - please keep this window open.
echo.

REM ---------- 1. Python ----------
set "PYEXE="
for /f "delims=" %%i in ('py -3 -c "import sys;print(sys.executable) if sys.version_info>=(3,10) else None" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE for /f "delims=" %%i in ('python -c "import sys;print(sys.executable) if sys.version_info>=(3,10) else None" 2^>nul') do set "PYEXE=%%i"
if not defined PYEXE (
  echo [1/4] Installing Python 3.12 ...
  echo STEP python-install >> "%LOG%"
  winget install -e --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements >> "%LOG%" 2>&1
  if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
)
if not defined PYEXE (
  echo ERROR: Python could not be installed automatically. >> "%LOG%"
  echo ERROR: Python could not be installed. Install it from https://www.python.org/downloads/ then run setup.bat again.
  pause
  exit /b 1
)
echo [1/4] Python: %PYEXE%
echo PYTHON %PYEXE% >> "%LOG%"

REM ---------- 2. ffmpeg (needed for uploaded video files) ----------
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [2/4] Installing ffmpeg ...
  echo STEP ffmpeg-install >> "%LOG%"
  winget install -e --id Gyan.FFmpeg --silent --accept-package-agreements --accept-source-agreements >> "%LOG%" 2>&1
)
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
where ffmpeg >> "%LOG%" 2>&1 && (echo [2/4] ffmpeg: OK) || (echo [2/4] ffmpeg not found: YouTube links will still work. & echo FFMPEG missing >> "%LOG%")

REM ---------- 3. App packages ----------
echo [3/4] Installing VidSense packages (a few minutes the first time) ...
echo STEP venv >> "%LOG%"
if not exist ".venv\Scripts\python.exe" "%PYEXE%" -m venv .venv >> "%LOG%" 2>&1
if not exist ".venv\Scripts\python.exe" (
  echo ERROR: could not create .venv >> "%LOG%"
  echo ERROR: could not create the Python environment. See setup.log.
  pause
  exit /b 1
)
echo STEP pip >> "%LOG%"
".venv\Scripts\python.exe" -m pip install --upgrade pip >> "%LOG%" 2>&1
".venv\Scripts\python.exe" -m pip install "fastapi>=0.115" "uvicorn[standard]>=0.30" "python-multipart>=0.0.9" "pydantic>=2.7" "google-genai>=1.20" "anthropic>=0.40" "yt-dlp>=2024.10" >> "%LOG%" 2>&1
if errorlevel 1 (
  echo ERROR: pip install failed >> "%LOG%"
  echo ERROR: installing the packages failed. Check the internet connection, then run setup.bat again.
  pause
  exit /b 1
)
echo SETUP-OK >> "%LOG%"
if not exist ".env" copy ".env.example" ".env" >nul

REM ---------- 4. Start ----------
echo [4/4] Starting VidSense ...
call "%~dp0run.bat"
