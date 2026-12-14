@echo off
REM Back to local-only (127.0.0.1) and remove the firewall rule. Run as Administrator.
cd /d %~dp0..
powershell -NoProfile -Command "(Get-Content .streamlit\config.toml) -replace '^address = .*', 'address = \"127.0.0.1\"' | Set-Content .streamlit\config.toml"
netsh advfirewall firewall delete rule name="GeoMag dashboard 8501"
