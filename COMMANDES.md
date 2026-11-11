# Guide des Commandes – Vidéosurveillance Parking (Personne 2)

Ce document rassemble toutes les commandes prêtes à copier-coller dans votre terminal **PowerShell** ou **CMD**.

---

## 1. Avec Docker (Recommandé – 0 installation sur votre PC)

### A. Construire l'image Docker du nœud Edge
À exécuter depuis la racine du projet (`C:\Users\Donia\Desktop\video_de_surveillance`) :
```powershell
docker build -t fog-edge:local ./fog-edge
```

---

### B. Lancer le Benchmark FPS matériel (Semaine 1)
Mesure les FPS, la latence en millisecondes, le CPU et la RAM pour les 4 modes de vision :
```powershell
docker run --rm fog-edge:local python scripts/benchmark_fps.py
```

*Avec une vidéo d'évaluation spécifique :*
```powershell
docker run --rm -v "${PWD}/eval/videos:/data" fog-edge:local python scripts/benchmark_fps.py --video /data/bagarre-01.mp4
```

---

### C. Lancer les Tests Unitaires & Intégration
Exécute tous les tests avec mesure de la couverture de code :
```powershell
docker run --rm fog-edge:local python -m pytest tests/ -v
```

---

### D. Lancer l'Évaluation de la Chaîne (`eval/`)
Calcule le rappel, la précision, le délai de détection et les fausses alertes par heure :
```powershell
docker run --rm -v "${PWD}/eval:/app/eval" fog-edge:local python eval/run_eval.py
```

---

### E. Simuler une caméra de parking (Relecture vidéo en boucle)
Rejoue une vidéo en boucle à 5 images/seconde :
```powershell
docker run --rm -v "${PWD}/eval/videos:/data" fog-edge:local python scripts/replay_video.py --video /data/bagarre-01.mp4 --fps 5.0
```

---

### F. Démarrer le Nœud Fog-Edge complet (Capture + Tracking + Pose + MQTT)
Démarre le service complet de la caméra 01 :
```powershell
docker run --rm -it `
  -e SITE=parking-nord `
  -e CAMERA_ID=cam-01 `
  -e FOG_NODE=edge-1 `
  -e SOURCE=file:/data/sample.mp4 `
  -e MQTT_HOST=host.docker.internal `
  -e MQTT_PORT=1883 `
  -p 9100:9100 `
  fog-edge:local
```

---

## 2. En Local (Python pur – Sans Docker)

Certains scripts n'ont aucune dépendance tierce et tournent directement avec votre Python standard :

### A. Lancer l'évaluation directement
```powershell
python eval/run_eval.py
```

### B. Tester le domaine et l'application sans installer de bibliothèque
```powershell
python .gemini/antigravity/brain/258ec507-96c7-4332-8414-6b9795a226dd/scratch/test_verifier.py
```

---

## 3. Si vous préférez installer l'environnement Python virtuel sur votre PC

```powershell
cd fog-edge

# 1. Créer et activer l'environnement virtuel
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Installer les dépendances
pip install -e ".[dev]"

# 3. Télécharger les modèles YOLO officiels
python -c "from ultralytics import YOLO; YOLO('yolov8n.pt'); YOLO('yolov8n-pose.pt')"

# 4. Lancer les tests
pytest tests/ -v

# 5. Lancer le benchmark
python scripts/benchmark_fps.py

# 6. Démarrer le nœud edge
python -m fog_edge.main
```

---

## 4. Script Interactif Clé en Main

Un script interactif PowerShell est également mis à votre disposition à la racine du projet :
```powershell
.\run.ps1
```
Il vous affiche un menu numéroté pour lancer chaque action en appuyant simplement sur `1`, `2`, `3`...

