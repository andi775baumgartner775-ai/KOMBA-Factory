@echo off
rem Einrichtung per Doppelklick: ruft install.ps1 mit erlaubter Ausfuehrung nur fuer diesen Aufruf auf.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
