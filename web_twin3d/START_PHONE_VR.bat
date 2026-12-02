@echo off
rem Starts the 3D twin so a phone on the same Wi-Fi can open it (Phone VR / Gear VR).
rem The addresses to open on the phone are printed below.
cd /d "%~dp0"
set "PY="
if exist "..\.venv\Scripts\python.exe" set "PY=..\.venv\Scripts\python.exe"
if not defined PY if exist "..\venv\Scripts\python.exe" set "PY=..\venv\Scripts\python.exe"
if not defined PY (
  where py >nul 2>nul && (set "PY=py -3") || (set "PY=python")
)
echo Starting the 3D twin for Phone VR with %PY% ...
%PY% serve_twin3d.py --phone %*
echo.
echo The 3D twin server has stopped.
pause
