@echo off
setlocal
rem ======================================================================
rem  DEMO SUR 3 PC (ou 2 PC) - a lancer sur le PC1 (Mahmoud)
rem  PC1 : Mosquitto + API + dashboard + fog-hub + moniteur + noeud edge-1
rem  PC2 (Amin) et PC3 (Donia) lancent ensuite leur propre fichier .bat.
rem
rem  >>> A MODIFIER : les adresses IP de PC2 et PC3 (commande ipconfig sur
rem      leur PC, ligne "Adresse IPv4").
rem  >>> Donia absente ? Laisser PC3_IP VIDE : le noeud edge-3 (cam-03)
rem      tourne alors aussi sur CE PC.
rem ======================================================================
set "PC2_IP=192.168.0.175"
set "PC3_IP=192.168.0.31"

rem  DEMO OFFLOADING (facultatif) : mettre par exemple 95 pour que le PC1 se
rem  declare surcharge ; sa pose part alors vers le PC le moins charge.
rem  Laisser vide pour le vrai CPU.
set "SIMULATE_CPU="
set "CPU_OPT="
if defined SIMULATE_CPU set "CPU_OPT=--simulate-cpu %SIMULATE_CPU%"

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
set "PY=%ROOT%\fog-edge\.venv\Scripts\python.exe"
set "START=start"
if defined DEMO_DRYRUN set "START=echo start"

rem  Adresse de CE PC sur le reseau (trouvee toute seule) : le dashboard est
rem  alors visible depuis les autres PC sur http://<cette adresse>:5173
set "MY_IP="
for /f "usebackq delims=" %%A in (`powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0_mon_ip.ps1"`) do set "MY_IP=%%A"
set "SELF=%MY_IP%"
if not defined MY_IP set "SELF=localhost"

rem  cam-03 : sur le PC de Donia, ou sur ce PC si PC3_IP est vide
set "CAM3_HOST=%PC3_IP%"
if not defined PC3_IP set "CAM3_HOST=%SELF%"

rem  Chaque camera : son PC d'abord, puis les autres PC separes par "|". Si son noeud
rem  tombe, un autre noeud la reprend et sert la video CHEZ LUI (meme port) : le
rem  dashboard et le hub la retrouvent a l'adresse suivante.
set "FEEDS=cam-01=http://%SELF%:8101|http://%PC2_IP%:8101|http://%CAM3_HOST%:8101,cam-02=http://%PC2_IP%:8102|http://%SELF%:8102|http://%CAM3_HOST%:8102,cam-03=http://%CAM3_HOST%:8103|http://%SELF%:8103|http://%PC2_IP%:8103"
set "SNAP=cam-01=http://127.0.0.1:8101/snapshot.jpg|http://%PC2_IP%:8101/snapshot.jpg|http://%CAM3_HOST%:8101/snapshot.jpg,cam-02=http://%PC2_IP%:8102/snapshot.jpg|http://127.0.0.1:8102/snapshot.jpg|http://%CAM3_HOST%:8102/snapshot.jpg,cam-03=http://%CAM3_HOST%:8103/snapshot.jpg|http://127.0.0.1:8103/snapshot.jpg|http://%PC2_IP%:8103/snapshot.jpg"
rem  Donnes aux fenetres par l'environnement : un "|" dans la ligne "start" serait
rem  pris pour un tube par cmd.
set "VITE_CAMERA_FEEDS=%FEEDS%"
set "SNAPSHOT_URLS=%SNAP%"

echo PC2 (Amin)  = %PC2_IP%
if defined PC3_IP (echo PC3 ^(Donia^) = %PC3_IP%) else (echo PC3 ^(Donia^) = absente : edge-3 / cam-03 tourne sur CE PC)
if defined MY_IP (
  echo IP de CE PC = %MY_IP%  ^(a donner a Amin et Donia, pour PC1_IP^)
  echo Dashboard pour les autres PC : http://%MY_IP%:5173
) else (
  echo [ATTENTION] Pas de reseau trouve : le dashboard ne sera visible que sur ce PC.
)
echo.

call "%~dp0_mosquitto.bat" || exit /b 1

echo Lancement des fenetres...
%START% "DEMO 1 - API" cmd /k "cd /d "%ROOT%\cloud-api" & set "MQTT_ENABLED=true" & .venv\Scripts\python.exe -m uvicorn alerts_api.main:create_app --factory --port 8000"
%START% "DEMO 2 - Dashboard" cmd /k "cd /d "%ROOT%\dashboard" & npm run dev -- --host 0.0.0.0"
%START% "DEMO 3 - Fog-hub" cmd /k "cd /d "%ROOT%\fog-hub" & "%PY%" run_hub.py --zones-dir ..\fog-edge\config\epfl"
%START% "DEMO 4 - Moniteur MQTT" cmd /k "cd /d "%ROOT%\fog-edge" & "%PY%" simulation\mqtt_monitor.py"
if not defined DEMO_DRYRUN timeout /t 5 /nobreak >nul
%START% "DEMO 5 - Noeud edge-1" cmd /k "cd /d "%ROOT%\fog-edge" & "%PY%" simulation\node.py --node edge-1 --backup cam-02 cam-03 --loop --pose --stream-host 0.0.0.0 %CPU_OPT%"
if not defined PC3_IP (
  if not defined DEMO_DRYRUN timeout /t 3 /nobreak >nul
  %START% "DEMO 6 - Noeud edge-3 (a la place de Donia)" cmd /k "cd /d "%ROOT%\fog-edge" & "%PY%" simulation\node.py --node edge-3 --backup cam-01 cam-02 --loop --pose --stream-host 0.0.0.0"
)

if not defined DEMO_DRYRUN timeout /t 8 /nobreak >nul
%START% "" http://localhost:5173
echo.
if defined PC3_IP (echo PC1 pret. Maintenant Amin et Donia lancent leur fichier .bat.) else (echo PC1 pret. Maintenant Amin lance demo-pc2-amin.bat.)
echo Le moniteur (fenetre 4) doit montrer edge-1, edge-2 et edge-3 "en ligne".
if not defined DEMO_DRYRUN pause
