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
call "%~dp0_noeud.bat"
