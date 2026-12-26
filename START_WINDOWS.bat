@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    where py >nul 2>nul
    if errorlevel 1 (
        echo Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/
        echo Include the Python launcher during installation, then run this file again.
        pause
        exit /b 1
    )
    py -3.12 -m venv .venv
    if errorlevel 1 py -3 -m venv .venv
    if errorlevel 1 goto :failed
)
".venv\Scripts\python.exe" -c "import sys; assert (3,11) <= sys.version_info[:2] < (3,14), 'Please use 64-bit Python 3.11, 3.12 or 3.13'"
if errorlevel 1 goto :failed
if not exist ".venv\cpp_dependencies_ready" (
    echo Installing CPP Tracker dependencies. Internet access is needed for this first setup.
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
    type nul > ".venv\cpp_dependencies_ready"
)
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto :failed
exit /b 0
:failed
echo.
echo CPP Tracker could not start. Read the error above and the troubleshooting section in README.md.
pause
exit /b 1
