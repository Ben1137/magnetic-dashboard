@echo off
chcp 65001 >nul
REM Creates a self-signed HTTPS certificate (server\certs) for the names in config.ini [server] public_names.
REM Prefer a certificate from the org CA (ask IT) - put it in server\certs\geomag.crt / geomag.key.
cd /d %~dp0..
set PYTHONPATH=%CD%\backend
.venv\Scripts\python.exe -m core.tls %*
pause
