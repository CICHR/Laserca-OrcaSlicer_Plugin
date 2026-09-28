@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if errorlevel 1 (
    echo ERROR: Python 3 was not found.
    echo Install Python 3 and make sure the Python Launcher ^(py.exe^) is available.
    pause
    exit /b 1
)

py build_wheel.py
if errorlevel 1 (
    echo.
    echo BUILD FAILED.
    pause
    exit /b 1
)

echo.
echo Laserca wheel was written to the dist directory.
start "" explorer "%~dp0dist"
pause
