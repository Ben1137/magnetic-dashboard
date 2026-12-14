@echo off
chcp 65001 >nul
REM LATER STEP - only after IT approval. Opens the dashboard to the Survey of Israel internal network ONLY.
REM Usage (as Administrator):  open_to_org_network.bat 10.20.0.0/16
REM Before running: set  [auth] mode = ldap  (or password) in config.ini so every user must log in.
cd /d %~dp0..
if "%~1"=="" (echo Usage: open_to_org_network.bat ^<org-subnet e.g. 10.20.0.0/16^> & exit /b 1)
findstr /r /c:"^mode *= *none" config.ini >nul && (echo [auth] mode is still "none" in config.ini - set ldap/password first & exit /b 1)
powershell -NoProfile -Command "(Get-Content .streamlit\config.toml) -replace '^address = .*', 'address = \"0.0.0.0\"' | Set-Content .streamlit\config.toml"
netsh advfirewall firewall delete rule name="GeoMag dashboard 8501" >nul 2>nul
netsh advfirewall firewall add rule name="GeoMag dashboard 8501" dir=in action=allow protocol=TCP localport=8501 remoteip=%1 profile=domain
echo Done. From the org network: http://%COMPUTERNAME%:8501  (allowed source: %1, domain profile only)
