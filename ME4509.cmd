@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=python"
if exist ".venv\Scripts\python.exe" set "PYTHON=.venv\Scripts\python.exe"
"%PYTHON%" -B me4509.py %*
if errorlevel 1 (
    echo Check the installation steps in README.md.
    pause
    exit /b 1
)
