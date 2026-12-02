@echo off
setlocal
cd /d "%~dp0"
echo Britsmaid local website and admin
echo Website: http://127.0.0.1:8000/
echo Admin:   http://127.0.0.1:8000/admin
echo Keep this window open while using the website.
echo.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-local.ps1"
if errorlevel 1 (
    echo.
    echo The server could not start. Share the error shown above for help.
    pause
)
endlocal
