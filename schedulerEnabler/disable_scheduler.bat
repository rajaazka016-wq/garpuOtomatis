@echo off
setlocal

echo === Disable V-Class AGY Auto Scheduler ===
echo.

schtasks /query /tn "VClass_AGY_1230" >nul 2>&1
if %errorlevel% equ 0 (
    schtasks /change /tn "VClass_AGY_1230" /disable
    if %errorlevel% equ 0 (
        echo [OK] Task VClass_AGY_1230 di-disable.
    ) else (
        echo [WARN] Gagal disable task VClass_AGY_1230.
    )
) else (
    echo [INFO] Task VClass_AGY_1230 belum terdaftar.
)

schtasks /query /tn "VClass_AGY_2100" >nul 2>&1
if %errorlevel% equ 0 (
    schtasks /change /tn "VClass_AGY_2100" /disable
    if %errorlevel% equ 0 (
        echo [OK] Task VClass_AGY_2100 di-disable.
    ) else (
        echo [WARN] Gagal disable task VClass_AGY_2100.
    )
) else (
    echo [INFO] Task VClass_AGY_2100 belum terdaftar.
)

echo.
pause
