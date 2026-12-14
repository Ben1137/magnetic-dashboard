@echo off
REM Opening the dashboard to the Survey of Israel network is enabled in stage 8,
REM together with login by organisational (Active Directory) user.
REM Until then the server refuses to listen on anything but 127.0.0.1.
echo Not available yet: org-network access arrives with the org login (stage 8).
echo The dashboard stays reachable only from this server (http://localhost:8501).
pause
exit /b 1
