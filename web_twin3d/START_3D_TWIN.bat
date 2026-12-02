@echo off
rem Starts the 3D greenhouse walk-through with live sensors.
rem Uses the same Python, sign-in (.env) and Pi address as the desktop app.
cd /d "%~dp0"
set "PY="
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if not defined PY if exist "..\venv\Scripts\python.exe" set "PY=..\venv\Scripts\python.exe"
if not defined PY (
  where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
)
echo Starting the 3D twin with %PY% ...
%PY% serve_twin3d.py %*
echo.
echo The 3D twin server has stopped.
pause
