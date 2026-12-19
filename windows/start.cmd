@echo off
rem Startet die CAD Workbench offline aus der lokalen Umgebung (.venv). Optional: Projektordner als Argument
rem (auch per Drag and Drop eines Ordners auf diese Datei oder die Verknuepfung).
setlocal
set "ROOT=%~dp0.."
if not exist "%ROOT%\.venv\Scripts\python.exe" (
  echo Umgebung fehlt. Bitte zuerst windows\install.cmd ausfuehren.
  pause
  exit /b 6
)
rem App-Code immer aus diesem Ordner laden, auch wenn er nach der Installation verschoben wurde
set "PYTHONPATH=%ROOT%"
"%ROOT%\.venv\Scripts\python.exe" -m cadwb.service.launcher %*
if errorlevel 1 pause
