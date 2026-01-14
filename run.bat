@echo off
setlocal
cd /d "%~dp0"

if not exist "python\python.exe" (
    echo [ERROR] Embedded Python not found!
    echo Please make sure you extracted the full zip file.
    pause
    exit /b
)

echo Starting AntigWebUI...
python\python.exe webui.py
pause
