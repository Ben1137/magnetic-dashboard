@echo off
REM Run on a PC WITH internet (same Python version as the server) if geophyse1 has no internet.
REM Copy the resulting "wheels" folder next to install_server.bat on the server.
cd /d %~dp0..
py -3 -m pip download -r backend\requirements.txt -d wheels --only-binary=:all:
