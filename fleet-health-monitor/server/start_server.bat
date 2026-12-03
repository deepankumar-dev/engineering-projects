@echo off
cd /d "%~dp0"
start "FleetHealthMonitor" /min cmd /c "python app.py >> server.log 2>&1"
