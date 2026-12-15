@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
powershell -NoProfile -Command "if (Get-NetTCPConnection -LocalPort 8766 -State Listen -ErrorAction SilentlyContinue) { exit 1 } else { exit 0 }"
if errorlevel 1 (
  echo YARQA holo demo is already running.
) else (
  if not exist logs mkdir logs
  start "YARQA Holo Demo server - close this window or run Stop YARQA Holo Demo.bat to stop" /min cmd /c ""%~dp0.venv\Scripts\python.exe" -m uvicorn webui.app:app --host 127.0.0.1 --port 8766 > "%~dp0logs\webui_holo.log" 2>&1"
  echo Starting server - first start can take 1-2 minutes...
  powershell -NoProfile -Command "for($i=0;$i -lt 180;$i++){try{Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8766/api/health -TimeoutSec 2 | Out-Null; exit 0}catch{Start-Sleep -Seconds 1}}; exit 1"
)
start "" "http://127.0.0.1:8766/"
echo Holo demo: http://127.0.0.1:8766/   - stop it with "Stop YARQA Holo Demo.bat"
timeout /t 5 >nul
