@echo off
setlocal

set "PS_SCRIPT=C:\Users\Hp\Documents\devMode\forkVclassAutomation\auto_vclass_agy.ps1"
set "TASK_CMD=powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"%PS_SCRIPT%\""

echo === Enable V-Class AGY Auto Scheduler ===
echo Jadwal: 12:30 dan 21:00 WIB setiap hari
echo Script: %PS_SCRIPT%
echo.

schtasks /create /tn "VClass_AGY_1230" /tr "%TASK_CMD%" /sc daily /st 12:30 /rl limited /f
if %errorlevel% equ 0 (
    echo [OK] Task VClass_AGY_1230 aktif untuk jam 12:30.
) else (
    echo [ERR] Gagal membuat/enable task VClass_AGY_1230.
)

schtasks /create /tn "VClass_AGY_2100" /tr "%TASK_CMD%" /sc daily /st 21:00 /rl limited /f
if %errorlevel% equ 0 (
    echo [OK] Task VClass_AGY_2100 aktif untuk jam 21:00.
) else (
    echo [ERR] Gagal membuat/enable task VClass_AGY_2100.
)

echo.
pause
