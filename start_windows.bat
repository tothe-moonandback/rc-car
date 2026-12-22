@echo off
rem One-step setup and launch for Windows. Double-click it every time:
rem the first run installs everything, later runs just start the app.
setlocal
cd /d "%~dp0"
title RC car dashboard

if not exist "requirements.txt" goto :notextracted
set "PATH=%USERPROFILE%\.local\bin;%PATH%"

rem uv installs Python 3.11 inside your user folder, so nothing system-wide changes
where uv >nul 2>nul
if not errorlevel 1 goto :haveuv
echo ==^> Installing uv (Python manager)
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; [Net.ServicePointManager]::SecurityProtocol='Tls12'; irm https://github.com/astral-sh/uv/releases/latest/download/uv-installer.ps1 | iex"
where uv >nul 2>nul
if errorlevel 1 goto :failed
:haveuv

if exist ".venv\Scripts\python.exe" goto :havevenv
echo ==^> Creating the Python 3.11 environment
uv venv --python 3.11 .venv
if errorlevel 1 goto :failed
:havevenv

echo ==^> Checking libraries (the first time takes a few minutes)
uv pip install --python ".venv\Scripts\python.exe" -r requirements.txt
if errorlevel 1 goto :failed

rem Open the dashboard once the server answers
start "" /b powershell -NoProfile -Command "for($i=0;$i -lt 60;$i++){try{Invoke-WebRequest -UseBasicParsing http://localhost:8000 | Out-Null; Start-Process http://localhost:8000; break}catch{Start-Sleep 1}}"

echo ==^> Starting. Press Ctrl+C to stop.
".venv\Scripts\python.exe" app.py
if errorlevel 1 goto :failed
goto :end

:notextracted
echo Extract the zip first (right-click, Extract All), then run this file from the extracted folder.
goto :end

:failed
echo.
echo Something failed. Copy the text above and send it to Claude.

:end
pause
