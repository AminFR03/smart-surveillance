@echo off
setlocal
rem ======================================================================
rem  DEMO SUR 3 PC - a lancer sur le PC2 (Amin) : noeud edge-2, camera cam-02
rem  Lancer APRES que le PC1 (Mahmoud) soit pret.
rem
rem  >>> A MODIFIER : l'adresse IP du PC1 (Mahmoud la donne).
rem ======================================================================
set "PC1_IP=192.168.1.10"

set "NODE=edge-2"
set "BACKUP=cam-01 cam-03"
rem  Sa camera s'ouvre dans le navigateur (image en direct, sans les alertes)
set "CAM=cam-02"
set "CAM_PORT=8102"
call "%~dp0_noeud.bat"
