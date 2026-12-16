@echo off
REM Run on a PC WITH internet with Python 3.13 64-bit (same as the server) if geophyse1 has no internet.
REM Copy the resulting "wheels" folder next to install_server.bat on the server.
cd /d %~dp0..
py -3.13 -m pip download -r backend\requirements.txt -d wheels --only-binary=:all:
