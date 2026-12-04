@echo off
setlocal
title Breakpad Muslim Media
rem Double-click to start Breakpad and open it in your browser (Windows).
rem Keep this window open while you use Breakpad; close it to stop Breakpad.
cd /d "%~dp0backend"
set "URL=http://localhost:8000"
rem Checks use 127.0.0.1: Windows tries localhost over IPv6 first, which Breakpad does not listen on.
set "CHECK=http://127.0.0.1:8000/api/config"
rem Started from PowerShell 7, Windows PowerShell would inherit its module path and fail to load: use its own.
set "PSModulePath="

powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing '%CHECK%' -TimeoutSec 5 | Out-Null; exit 0 } catch { exit 1 }" >nul 2>nul
if not errorlevel 1 (
  echo Breakpad is already running: %URL%
  start "" "%URL%"
  exit /b 0
)

set "UV="
where uv >nul 2>nul && set "UV=uv"
if not defined UV if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
if not defined UV if exist "%USERPROFILE%\.cargo\bin\uv.exe" set "UV=%USERPROFILE%\.cargo\bin\uv.exe"
if not defined UV (
  echo First start: installing uv, the free tool that runs Breakpad and installs Python for it...
  powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
  if exist "%USERPROFILE%\.local\bin\uv.exe" set "UV=%USERPROFILE%\.local\bin\uv.exe"
  if exist "%USERPROFILE%\.cargo\bin\uv.exe" set "UV=%USERPROFILE%\.cargo\bin\uv.exe"
)
if not defined UV (
  echo Could not install uv. Install it from https://docs.astral.sh/uv/ and double-click this file again.
  pause
  exit /b 1
)

echo Starting Breakpad. The first start takes a few minutes; your browser opens when it is ready.
start "" /min powershell -NoProfile -WindowStyle Hidden -Command "for ($i = 0; $i -lt 600; $i++) { try { Invoke-WebRequest -UseBasicParsing '%CHECK%' -TimeoutSec 5 | Out-Null; Start-Process '%URL%'; break } catch { Start-Sleep -Seconds 2 } }"
"%UV%" run uvicorn breakpad.main:app --host 127.0.0.1 --port 8000
pause
