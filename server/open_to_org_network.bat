@echo off
chcp 65001 >nul
REM Run as administrator. Opens the dashboard to the Survey of Israel network:
REM   login with org (Active Directory) user or local dashboard users, HTTPS, firewall rule for the domain network only.
REM Optional argument: the org address range allowed through the firewall, e.g.  open_to_org_network.bat 10.0.0.0/8
REM Undo with close_to_network.bat.
cd /d %~dp0..
net session >nul 2>&1 || (echo Run this file as administrator ^(right click - Run as administrator^). & pause & exit /b 1)
if not exist .venv\Scripts\python.exe (echo Run install_server.bat first & pause & exit /b 1)
set PYTHONPATH=%CD%\backend
.venv\Scripts\python.exe -m core.netsetup open || (pause & exit /b 1)
for /f "tokens=2 delims== " %%p in ('findstr /r /c:"^port *=" config.ini') do set PORT=%%p
if "%PORT%"=="" set PORT=8501
netsh advfirewall firewall delete rule name="GeoMag dashboard %PORT%" >nul 2>nul
netsh advfirewall firewall add rule name="GeoMag dashboard %PORT%" dir=in action=allow protocol=TCP localport=%PORT% profile=domain >nul
echo Firewall: TCP %PORT% open for the domain network only.
.venv\Scripts\python.exe -m core.netsetup status
pause
