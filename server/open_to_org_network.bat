@echo off
chcp 65001 >nul
REM Run as administrator. Opens the dashboard to the Survey of Israel network on ONE TCP port (no login, http).
REM   open_to_org_network.bat 8501      (use the port agreed with IT / Omer; default = port in config.ini)
REM Writes GeoMag.url next to this folder: copy it to Amos' desktop.  Undo with close_to_network.bat.
cd /d %~dp0..
net session >nul 2>&1 || (echo Run this file as administrator ^(right click - Run as administrator^). & pause & exit /b 1)
if not exist .venv\Scripts\python.exe (echo Run install_server.bat first & pause & exit /b 1)
set PYTHONPATH=%CD%\backend
.venv\Scripts\python.exe -m core.netsetup open %1 || (pause & exit /b 1)
for /f "tokens=2 delims== " %%p in ('findstr /r /c:"^port *=" config.ini') do set PORT=%%p
if "%PORT%"=="" set PORT=8501
netsh advfirewall firewall delete rule name="GeoMag dashboard %PORT%" >nul 2>nul
netsh advfirewall firewall add rule name="GeoMag dashboard %PORT%" dir=in action=allow protocol=TCP localport=%PORT% profile=domain,private >nul
echo Windows firewall: TCP %PORT% open ^(domain/private network^).
echo Restart run_dashboard.bat. It must stay running on the server for Amos to reach the dashboard.
pause
