@echo off
setlocal

echo === Status V-Class AGY Auto Scheduler ===
echo.

schtasks /query /tn "VClass_AGY_1230" /fo LIST 2>nul
if %errorlevel% neq 0 echo [INFO] VClass_AGY_1230 belum terdaftar.

echo.
schtasks /query /tn "VClass_AGY_2100" /fo LIST 2>nul
if %errorlevel% neq 0 echo [INFO] VClass_AGY_2100 belum terdaftar.

echo.
pause
