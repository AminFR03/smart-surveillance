@echo off
setlocal
rem ======================================================================
rem  DEMO SUR 3 PC - a lancer sur le PC3 (Donia) : noeud edge-3, camera cam-03
rem  Lancer APRES que le PC1 (Mahmoud) soit pret.
rem
rem  >>> A MODIFIER : l'adresse IP du PC1 (Mahmoud la donne).
rem ======================================================================
set "PC1_IP=192.168.1.10"

set "NODE=edge-3"
set "BACKUP=cam-01 cam-02"
rem  Sa camera s'ouvre dans le navigateur (image en direct, sans les alertes)
set "CAM=cam-03"
set "CAM_PORT=8103"
rem  Fog-hub de SECOURS (hub-3, priorite 3) : en veille, il prend la place si le
rem  hub du PC1 ET celui d'Amin tombent. Mettre 0 pour ne pas le lancer.
set "HUB_SECOURS=1"
set "HUB_NODE=hub-3"
set "HUB_PRIORITY=3"
call "%~dp0_noeud.bat"
