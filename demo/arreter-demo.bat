@echo off
rem ======================================================================
rem  ARRETER LA DEMO : arrete l'API, le dashboard, le hub, le moniteur et
rem  les cameras / noeuds de CE PC, puis Mosquitto (si Docker tourne).
rem  Seuls les programmes de la demo (dossier smart-surveillance) sont arretes.
rem ======================================================================
echo Arret des programmes de la demo...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_arreter.ps1"

if defined DEMO_DRYRUN exit /b 0
docker info >nul 2>&1
if not errorlevel 1 (
  docker stop mosquitto >nul 2>&1 && echo Mosquitto arrete.
)
echo.
echo Termine. Les fenetres "DEMO ..." peuvent etre fermees.
pause
