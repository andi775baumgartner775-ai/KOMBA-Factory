@echo off
rem Startet die CAD Workbench offline aus der lokalen Umgebung (.venv). Optional: Projektordner als Argument.
setlocal
set "ROOT=%~dp0.."
if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo Umgebung fehlt. Bitte zuerst windows\install.ps1 ausfuehren.
  pause
  exit /b 6
)
"%ROOT%\.venv\Scripts\python.exe" -m cadwb.service.launcher %*
if errorlevel 1 pause
