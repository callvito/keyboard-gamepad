@echo off
cd /d "%~dp0"
if exist "%~dp0KeyboardGamepad.exe" (
    start "" "%~dp0KeyboardGamepad.exe" %*
    exit /b 0
)
if exist "%~dp0dist\KeyboardGamepad.exe" (
    start "" "%~dp0dist\KeyboardGamepad.exe" %*
    exit /b 0
)
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0main.py" %*
    pause
    exit /b %errorlevel%
)
echo KeyboardGamepad.exe or .venv not found.
pause
exit /b 1
