@echo off
rem Lance un noeud fog-edge (PC2 ou PC3). Utilise par demo-pc2-amin.bat et demo-pc3-donia.bat,
rem qui donnent PC1_IP, NODE et BACKUP.
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=%ROOT%\fog-edge\.venv\Scripts\python.exe"
set "START=start"
if defined DEMO_DRYRUN set "START=echo start"

if not exist "%PY%" (
  echo [ERREUR] Environnement Python introuvable : %PY%
  echo          Faire d abord l installation : parties 3 et 4 du guide PDF.
  pause
  exit /b 1
)

echo Noeud %NODE% - PC1 = %PC1_IP%
echo Adresse(s) IP de CE PC (a donner a Mahmoud) :
if not defined DEMO_DRYRUN ipconfig | findstr /C:"IPv4"
echo.
echo Test de connexion au broker MQTT du PC1 (%PC1_IP%:1883)...
if not defined DEMO_DRYRUN (
  powershell -NoProfile -Command "if (Test-NetConnection %PC1_IP% -Port 1883 -InformationLevel Quiet -WarningAction SilentlyContinue) { exit 0 } else { exit 1 }"
  if errorlevel 1 (
    echo.
    echo [ERREUR] Le PC1 ne repond pas sur %PC1_IP%:1883.
    echo          Verifier : meme Wi-Fi, bonne adresse PC1_IP dans ce fichier,
    echo          PC1 lance, pare-feu du PC1 ouvert sur le port 1883.
    echo.
    pause
    exit /b 1
  )
)
echo Connexion OK.

%START% "DEMO - Noeud %NODE%" cmd /k "cd /d "%ROOT%\fog-edge" & "%PY%" simulation\node.py --node %NODE% --backup %BACKUP% --loop --pose --mqtt-host %PC1_IP% --stream-host 0.0.0.0"
echo Le noeud %NODE% est lance dans une nouvelle fenetre (Ctrl+C pour l'arreter).
if not defined CAM_PORT exit /b 0
echo.
echo Ouverture de la camera %CAM% dans le navigateur dans 25 s (le temps de charger YOLO)...
echo Si la page reste vide : attendre un peu puis appuyer sur F5.
if not defined DEMO_DRYRUN timeout /t 25 >nul
%START% "" http://localhost:%CAM_PORT%/stream.mjpg
exit /b 0
