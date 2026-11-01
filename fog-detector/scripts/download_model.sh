#!/usr/bin/env bash
set -euo pipefail
mkdir -p models
[ -f models/yolov8n.pt ] || curl -L -o models/yolov8n.pt \
  https://github.com/ultralytics/assets/releases/download/v8.3.0/yolov8n.pt
