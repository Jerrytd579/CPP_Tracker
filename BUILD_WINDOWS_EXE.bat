@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Run START_WINDOWS.bat once first, then close the app and run this file again.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -m pip install "pyinstaller>=6.11,<7"
if errorlevel 1 goto :failed
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onedir --name CPP_Tracker --collect-all av --add-data "demo;demo" app.py
if errorlevel 1 goto :failed
echo.
echo Build created in dist\CPP_Tracker\CPP_Tracker.exe
echo Keep the entire dist\CPP_Tracker folder together when copying it to another PC.
pause
exit /b 0
:failed
echo Build failed. Read the error above.
pause
exit /b 1
