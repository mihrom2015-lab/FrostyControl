@echo off
setlocal
cd /d "%~dp0"

for /f "delims=" %%P in ('where pythonw.exe 2^>nul') do (
    start "" "%%P" "%~dp0main.py"
    exit /b 0
)

echo pythonw.exe was not found. Install Python for Windows, then try again.
pause
