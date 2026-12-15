@echo off
powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort 8766 -State Listen -ErrorAction SilentlyContinue; if ($c) { $c | Select-Object -ExpandProperty OwningProcess -Unique | ForEach-Object { Stop-Process -Id $_ -Force }; Write-Host 'YARQA holo demo (port 8766) stopped.' } else { Write-Host 'YARQA holo demo (port 8766) was not running.' }"
timeout /t 4 >nul
