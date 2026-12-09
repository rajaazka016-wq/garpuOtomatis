@echo off
set PROJECT_DIR=C:\Users\Hp\Documents\devMode\forkVclassAutomation
set VBS_FILE=%PROJECT_DIR%\start_bot_silent.vbs

echo Mendaftarkan Task Scheduler untuk Bot Telegram V-Class...
schtasks /create /tn "VClassTelegramBot" /tr "wscript.exe \"%VBS_FILE%\"" /sc onlogon /f /rl limited

if %errorlevel% equ 0 (
    echo Berhasil! Bot akan otomatis jalan di background tiap kali lo login Windows.
) else (
    echo Gagal mendaftarkan task scheduler.
)
pause
