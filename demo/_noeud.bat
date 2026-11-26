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
set "PC1_OK=1"
if not defined DEMO_DRYRUN (
  powershell -NoProfile -Command "if (Test-NetConnection %PC1_IP% -Port 1883 -InformationLevel Quiet -WarningAction SilentlyContinue) { exit 0 } else { exit 1 }"
  if errorlevel 1 set "PC1_OK="
)
if defined PC1_OK (
  echo Connexion OK.
) else (
  echo.
  echo [ATTENTION] Le PC1 ne repond pas encore sur %PC1_IP%:1883.
  echo             Le noeud se lance quand meme et se connectera tout seul
  echo             des que le PC1 sera pret.
  echo             Si rien ne change : meme Wi-Fi ? bonne adresse PC1_IP dans
  echo             ce fichier ? pare-feu du PC1 ouvert sur le port 1883 ?
  echo.
)

%START% "DEMO - Noeud %NODE%" cmd /k "cd /d "%ROOT%\fog-edge" & "%PY%" simulation\node.py --node %NODE% --backup %BACKUP% --loop --pose --mqtt-host %PC1_IP% --stream-host 0.0.0.0"
echo Le noeud %NODE% est lance dans une nouvelle fenetre (Ctrl+C pour l'arreter).
if not defined CAM_PORT exit /b 0
echo.
echo Dans 25 s (le temps de charger YOLO), le navigateur ouvre :
echo   - la camera %CAM% de ce PC : http://localhost:%CAM_PORT%/stream.mjpg
echo   - le dashboard du PC1      : http://%PC1_IP%:5173
echo Si une page reste vide : attendre un peu puis appuyer sur F5.
if not defined DEMO_DRYRUN timeout /t 25 >nul
%START% "" http://localhost:%CAM_PORT%/stream.mjpg
%START% "" http://%PC1_IP%:5173
exit /b 0
