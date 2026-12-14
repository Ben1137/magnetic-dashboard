@echo off
REM Run as administrator. Returns the dashboard to "this server only".
cd /d %~dp0..
powershell -NoProfile -Command "(Get-Content config.ini) -replace '^host\s*=.*', 'host = 127.0.0.1' | Set-Content config.ini"
netsh advfirewall firewall delete rule name="GeoMag dashboard 8501" >nul 2>nul
echo Done. The dashboard is reachable only from this server (restart run_dashboard.bat).
pause
