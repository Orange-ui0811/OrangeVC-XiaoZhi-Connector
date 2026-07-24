@echo off
setlocal
cd /d "%~dp0"

where python >nul 2>nul || goto :python_missing
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" || goto :python_missing

if not exist ".venv\Scripts\pythonw.exe" (
  echo Preparing OrangeVC XiaoZhi Connector for first use...
  python -m venv .venv || goto :setup_error
  ".venv\Scripts\python.exe" -m pip install --upgrade pip || goto :setup_error
  ".venv\Scripts\python.exe" -m pip install -e . || goto :setup_error
)

start "" ".venv\Scripts\pythonw.exe" -m orangevc_xiaozhi_connector.gui
exit /b 0

:python_missing
echo Python 3.11 or newer was not found.
echo Install Python from https://www.python.org/downloads/ and enable "Add Python to PATH".
pause
exit /b 1

:setup_error
echo.
echo Setup failed. Check Python 3.11+, network access, and proxy settings, then try again.
pause
exit /b 1
