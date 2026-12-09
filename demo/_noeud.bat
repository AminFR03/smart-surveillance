@echo off
rem Lance un noeud fog-edge (PC2 ou PC3). Utilise par demo-pc2-amin.bat et demo-pc3-donia.bat,
rem qui donnent PC1_IP, NODE et BACKUP.
for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=%ROOT%\fog-edge\.venv\Scripts\python.exe"
set "START=start"
if defined DEMO_DRYRUN set "START=echo start"

if not exist "%PY%" (
  echo [ERREUR] Environnement Python introuvable : %PY%
  echo          Faire d abord l installation : voir README.md, partie Installation.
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
rem  Images cles du hub de secours : sa propre camera en local, les autres via le PC1.
rem  Puis les autres adresses ("|") : une camera reprise par un autre noeud est servie
rem  chez lui, sur le meme port.
set "H1=%PC1_IP%" & set "H2=%PC1_IP%" & set "H3=%PC1_IP%"
if "%CAM%"=="cam-01" set "H1=127.0.0.1"
if "%CAM%"=="cam-02" set "H2=127.0.0.1"
if "%CAM%"=="cam-03" set "H3=127.0.0.1"
set "HUB_SNAP=cam-01=http://%H1%:8101/snapshot.jpg|http://%PC1_IP%:8101/snapshot.jpg|http://127.0.0.1:8101/snapshot.jpg,cam-02=http://%H2%:8102/snapshot.jpg|http://%PC1_IP%:8102/snapshot.jpg|http://127.0.0.1:8102/snapshot.jpg,cam-03=http://%H3%:8103/snapshot.jpg|http://%PC1_IP%:8103/snapshot.jpg|http://127.0.0.1:8103/snapshot.jpg"
rem  Donne par l'environnement : un "|" dans la ligne "start" serait pris pour un tube.
set "SNAPSHOT_URLS=%HUB_SNAP%"
if "%HUB_SECOURS%"=="1" (
  %START% "DEMO - Fog-hub de secours (%HUB_NODE%)" cmd /k "cd /d "%ROOT%\fog-hub" & "%PY%" run_hub.py --hub-node %HUB_NODE% --priority %HUB_PRIORITY% --mqtt-host %PC1_IP% --zones-dir ..\fog-edge\config\epfl --outbox data\fog_hub_outbox-%HUB_NODE%.db"
  echo Fog-hub de secours %HUB_NODE% ^(priorite %HUB_PRIORITY%^) lance : en veille tant que le hub du PC1 marche.
)
if not defined CAM_PORT exit /b 0
echo.
rem  Dashboard "camera seule" de ce PC (sans alertes ni compteurs) : il faut Node.js
rem  et "npm ci" dans le dossier dashboard. Sinon : page simple de la camera.
if exist "%ROOT%\dashboard\node_modules" (
  %START% "DEMO - Dashboard camera %CAM%" cmd /k "cd /d "%ROOT%\dashboard" & set "VITE_VIEW=cameras" & set "VITE_CAMERA_FEEDS=%CAM%=http://localhost:%CAM_PORT%" & npm run dev"
  set "PAGE=http://localhost:5173"
) else (
  echo [INFO] Node.js / dashboard pas installe sur ce PC : page simple de la camera.
  echo        Pour le vrai dashboard : installer Node.js 20+, puis "npm ci" dans dashboard.
  set "PAGE=http://localhost:%CAM_PORT%/stream.mjpg"
)
echo Dans 25 s (le temps de charger YOLO), le navigateur ouvre : %PAGE%
echo   (camera %CAM% de ce PC, sans les alertes)
echo Dashboard complet avec les alertes, sur le PC1 : http://%PC1_IP%:5173
echo Si la page reste vide : attendre un peu puis appuyer sur F5.
if not defined DEMO_DRYRUN timeout /t 25 >nul
%START% "" %PAGE%
exit /b 0
