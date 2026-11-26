@echo off
REM VidSense by AlgerixLabs - start the app (runs setup.bat the first time).
setlocal EnableExtensions
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  call "%~dp0setup.bat"
  exit /b
)
title VidSense - keep this window open
set "PATH=%LOCALAPPDATA%\Microsoft\WinGet\Links;%PATH%"
where ffmpeg >nul 2>nul || for /d %%d in ("%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*") do for /d %%e in ("%%~d\ffmpeg-*") do set "PATH=%%~e\bin;%PATH%"
if not exist ".env" copy ".env.example" ".env" >nul
echo.
echo  VidSense is running at http://127.0.0.1:8000
echo  Keep this window open while you use it. Close it to stop VidSense.
echo.
start "" msedge "http://127.0.0.1:8000"
".venv\Scripts\python.exe" -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir app --timeout-graceful-shutdown 3 > "%~dp0server.log" 2>&1
echo.
echo VidSense stopped. If this was not on purpose, see server.log.
pause
