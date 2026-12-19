@echo off
rem cad-cli fuer Claude Code und Codex: im Projektordner aufrufen, z. B. cad-cli --json context
"%~dp0..\..\.venv\Scripts\python.exe" -m cadwb.cli.main %*
