@echo off
chcp 65001 >nul
REM Local dashboard users (config.ini [auth] mode = password):
REM   manage_users.bat add amos      manage_users.bat remove amos
REM Org (AD) users are not created here: list them in config.ini [auth] allowed_users / viewer_users.
cd /d %~dp0..
set PYTHONPATH=%CD%\backend
.venv\Scripts\python.exe -m core.auth %*
pause
