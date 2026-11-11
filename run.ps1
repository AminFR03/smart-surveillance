# Script d'exécution interactif pour Personne 2 (Fog-Edge / IA)
# Usage : .\run.ps1

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  Vidéosurveillance de Parking - Menu Personne 2 (Edge/IA)" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "1. [Docker] Construire l'image (docker build)" -ForegroundColor Yellow
Write-Host "2. [Docker] Lancer le Benchmark FPS matériel" -ForegroundColor Yellow
Write-Host "3. [Docker] Lancer tous les tests unitaires et intégration" -ForegroundColor Yellow
Write-Host "4. [Docker] Lancer l'évaluation de la chaîne (run_eval.py)" -ForegroundColor Yellow
Write-Host "5. [Docker] Simuler une caméra (replay_video.py)" -ForegroundColor Yellow
Write-Host "6. [Docker] Démarrer le nœud fog-edge complet (main)" -ForegroundColor Yellow
Write-Host "7. [Local]  Lancer l'évaluation directement (sans Docker)" -ForegroundColor Green
Write-Host "8. [Local]  Vérifier les tests du domaine (sans dépendance)" -ForegroundColor Green
Write-Host "0. Quitter" -ForegroundColor Red
Write-Host ""

$choice = Read-Host "Entrez votre choix (0-8)"

switch ($choice) {
    "1" {
        Write-Host "`n>>> Construction de l'image Docker fog-edge:local..." -ForegroundColor Cyan
        docker build -t fog-edge:local ./fog-edge
    }
    "2" {
        Write-Host "`n>>> Exécution du benchmark FPS dans Docker..." -ForegroundColor Cyan
        docker run --rm fog-edge:local python scripts/benchmark_fps.py
    }
    "3" {
        Write-Host "`n>>> Exécution des tests unitaires dans Docker..." -ForegroundColor Cyan
        docker run --rm fog-edge:local python -m pytest tests/ -v
    }
    "4" {
        Write-Host "`n>>> Exécution de l'évaluation run_eval.py dans Docker..." -ForegroundColor Cyan
        docker run --rm -v "${PWD}/eval:/app/eval" fog-edge:local python eval/run_eval.py
    }
    "5" {
        $video = Read-Host "Chemin de la vidéo (défaut: eval/videos/bagarre-01.mp4)"
        if (-not $video) { $video = "eval/videos/bagarre-01.mp4" }
        Write-Host "`n>>> Relecture de la vidéo $video..." -ForegroundColor Cyan
        docker run --rm -v "${PWD}/eval/videos:/data" fog-edge:local python scripts/replay_video.py --video /data/bagarre-01.mp4 --fps 5.0
    }
    "6" {
        Write-Host "`n>>> Démarrage du conteneur fog-edge..." -ForegroundColor Cyan
        docker run --rm -it `
          -e SITE=parking-nord `
          -e CAMERA_ID=cam-01 `
          -e FOG_NODE=edge-1 `
          -e SOURCE=file:/data/sample.mp4 `
          -e MQTT_HOST=host.docker.internal `
          -e MQTT_PORT=1883 `
          -p 9100:9100 `
          fog-edge:local
    }
    "7" {
        Write-Host "`n>>> Exécution locale de run_eval.py..." -ForegroundColor Cyan
        python eval/run_eval.py
    }
    "8" {
        Write-Host "`n>>> Vérification locale des 8 suites de tests du domaine..." -ForegroundColor Cyan
        python .gemini/antigravity/brain/258ec507-96c7-4332-8414-6b9795a226dd/scratch/test_verifier.py
    }
    "0" {
        Write-Host "Au revoir !" -ForegroundColor Yellow
        exit
    }
    Default {
        Write-Host "Choix invalide." -ForegroundColor Red
    }
}

