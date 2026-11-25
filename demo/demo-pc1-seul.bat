@echo off
setlocal
rem ======================================================================
rem  DEMO SUR UN SEUL PC (PC1) : cloud + fog-hub + 3 cameras sur ce PC
rem  Double-cliquer ce fichier. Il ouvre 5 fenetres :
rem    1 API   2 dashboard   3 fog-hub   4 moniteur MQTT   5 cameras
rem  Pour tout arreter : double-cliquer arreter-demo.bat
rem ======================================================================

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=%ROOT%\fog-edge\.venv\Scripts\python.exe"
set "START=start"
if defined DEMO_DRYRUN set "START=echo start"

call "%~dp0_mosquitto.bat" || exit /b 1

echo Lancement des fenetres...
%START% "DEMO 1 - API" cmd /k "cd /d "%ROOT%\cloud-api" & set "MQTT_ENABLED=true" & .venv\Scripts\python.exe -m uvicorn alerts_api.main:create_app --factory --port 8000"
%START% "DEMO 2 - Dashboard" cmd /k "cd /d "%ROOT%\dashboard" & npm run dev"
%START% "DEMO 3 - Fog-hub" cmd /k "cd /d "%ROOT%\fog-hub" & "%PY%" run_hub.py --zones-dir ..\fog-edge\config\epfl"
%START% "DEMO 4 - Moniteur MQTT" cmd /k "cd /d "%ROOT%\fog-edge" & "%PY%" simulation\mqtt_monitor.py"
if not defined DEMO_DRYRUN timeout /t 5 /nobreak >nul
%START% "DEMO 5 - Cameras" cmd /k "cd /d "%ROOT%\fog-edge" & "%PY%" simulation\main.py --loop --pose"

if not defined DEMO_DRYRUN timeout /t 8 /nobreak >nul
%START% "" http://localhost:5173
echo.
echo Tout est lance. Le dashboard s'ouvre dans le navigateur (http://localhost:5173).
echo Les cameras apparaissent apres environ 20 s (chargement de YOLO).
if not defined DEMO_DRYRUN pause
