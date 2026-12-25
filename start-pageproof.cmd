@echo off
rem Double-click to start PageProof. Options: see scripts\deployment\start_app.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\deployment\start_app.ps1" %*
