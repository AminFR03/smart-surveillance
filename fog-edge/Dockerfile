# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base

LABEL maintainer="Personne 2 - Fog Edge / IA"
LABEL description="Smart Parking Surveillance Fog Edge Camera Node"

ENV DEBIAN_FRONTEND=noninteractive
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# Install OS libraries required for OpenCV headless and ffmpeg video encoding
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxext6 \
    libxrender-dev \
    libgomp1 \
    curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy project definition and source code
COPY pyproject.toml .
COPY src/ src/
COPY config/ config/
COPY scripts/ scripts/

# Install PyTorch CPU first for lightweight and fast build on edge CPU
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir "lap>=0.5.12" "lapx>=0.5.2" && \
    pip install --no-cache-dir .

# Pre-cache YOLO models at build time so the container runs immediately without re-downloading
RUN python -c "from ultralytics import YOLO; YOLO('yolov8n.pt'); YOLO('yolov8n-pose.pt')"

# Create runtime directories for data persistence and models
RUN mkdir -p /data /models /config

# Non-root user for security (read-only root compatibility)
RUN useradd -u 1000 -m foguser && \
    chown -R foguser:foguser /app /data /models /config

USER foguser

# Prometheus metrics port
EXPOSE 9100

# Healthcheck probing Prometheus telemetry endpoint
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:9100/metrics || exit 1

VOLUME ["/data", "/models", "/config"]

CMD ["python", "-m", "fog_edge.main"]
