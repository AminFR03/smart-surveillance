@echo off
chcp 65001 > nul
cls
echo ==========================================================
echo   Vidéosurveillance de Parking - Menu Personne 2 (Edge/IA)
echo ==========================================================
echo.
echo 1. [Docker] Construire l'image (docker build)
echo 2. [Docker] Lancer le Benchmark FPS matériel
echo 3. [Docker] Lancer tous les tests unitaires
echo 4. [Docker] Lancer l'évaluation de la chaîne (run_eval.py)
echo 5. [Docker] Démarrer le nœud fog-edge complet
echo 6. [Local]  Lancer l'évaluation directement (sans Docker)
echo 0. Quitter
echo.

set /p choix="Entrez votre choix (0-6) : "

if "%choix%"=="1" (
    echo.
    echo >>> Construction de l'image Docker fog-edge:local...
    docker build -t fog-edge:local ./fog-edge
    pause
    goto end
)
if "%choix%"=="2" (
    echo.
    echo >>> Exécution du benchmark FPS dans Docker...
    docker run --rm fog-edge:local python scripts/benchmark_fps.py
    pause
    goto end
)
if "%choix%"=="3" (
    echo.
    echo >>> Exécution des tests pytest dans Docker...
    docker run --rm fog-edge:local python -m pytest tests/ -v
    pause
    goto end
)
if "%choix%"=="4" (
    echo.
    echo >>> Exécution de l'évaluation run_eval.py dans Docker...
    docker run --rm -v "%cd%/eval:/app/eval" fog-edge:local python eval/run_eval.py
    pause
    goto end
)
if "%choix%"=="5" (
    echo.
    echo >>> Démarrage du conteneur fog-edge...
    docker run --rm -it -e SITE=parking-nord -e CAMERA_ID=cam-01 -e FOG_NODE=edge-1 -e SOURCE=file:/data/sample.mp4 -e MQTT_HOST=host.docker.internal -p 9100:9100 fog-edge:local
    pause
    goto end
)
if "%choix%"=="6" (
    echo.
    echo >>> Exécution locale de run_eval.py...
    python eval/run_eval.py
    pause
    goto end
)
if "%choix%"=="0" (
    exit /b
)

:end

