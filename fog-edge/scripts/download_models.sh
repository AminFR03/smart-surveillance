#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
MODELS_DIR="${PROJECT_ROOT}/models"

mkdir -p "${MODELS_DIR}"

echo "=== Téléchargement des modèles YOLOv8 pour fog-edge ==="
echo "Dossier cible: ${MODELS_DIR}"

# Utilise ultralytics pour télécharger automatiquement les poids officiels
python -c "
from ultralytics import YOLO
import shutil
import os

models_dir = '${MODELS_DIR}'
for model_name in ['yolov8n.pt', 'yolov8n-pose.pt']:
    target = os.path.join(models_dir, model_name)
    if not os.path.exists(target):
        print(f'Téléchargement de {model_name}...')
        model = YOLO(model_name)
        # ultralytics télécharge dans le répertoire courant ou cache
        if os.path.exists(model_name):
            shutil.move(model_name, target)
        print(f'{model_name} disponible dans {target}')
    else:
        print(f'{model_name} déjà présent dans {target}')
"

echo "=== Téléchargement terminé avec succès ==="
ls -lh "${MODELS_DIR}"
