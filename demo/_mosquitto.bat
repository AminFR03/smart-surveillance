@echo off
rem Demarre le broker MQTT (Mosquitto dans Docker). Utilise par les fichiers demo-pc1-*.bat.
if defined DEMO_DRYRUN (
  echo docker start mosquitto
  exit /b 0
)
docker info >nul 2>&1
if errorlevel 1 (
  echo.
  echo [ERREUR] Docker Desktop n'est pas lance.
  echo          Ouvrir Docker Desktop, attendre qu'il soit pret, puis relancer ce fichier.
  echo.
  pause
  exit /b 1
)
docker start mosquitto >nul 2>&1
if errorlevel 1 (
  echo Premier lancement : creation du conteneur mosquitto...
  docker run -d --name mosquitto -p 1883:1883 eclipse-mosquitto:2.0.20 mosquitto -c /mosquitto-no-auth.conf
  if errorlevel 1 (
    echo [ERREUR] Impossible de demarrer Mosquitto.
    pause
    exit /b 1
  )
)
echo Mosquitto (broker MQTT) : OK
exit /b 0
