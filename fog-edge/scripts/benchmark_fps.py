#!/usr/bin/env python3
"""Benchmark script to measure FPS, latency, CPU and RAM across 4 edge vision modes.

Modes evaluated:
1. Detection only at 640px and 320px
2. Detection + ByteTrack tracking
3. Pose estimation only
4. Detection + Tracking + Pose (worst case)
"""

import argparse
import os
import sys
import time

import numpy as np

try:
    import psutil
except ImportError:
    psutil = None  # type: ignore

try:
    import cv2
    from ultralytics import YOLO
except ImportError as e:
    print(
        f"Erreur d'import : {e}. Assurez-vous d'avoir installé ultralytics et opencv."
    )
    sys.exit(1)


def generate_synthetic_frames(
    num_frames: int = 60, width: int = 1280, height: int = 720
) -> list[np.ndarray]:
    """Generates synthetic video frames containing test rectangles and silhouettes."""
    frames = []
    for i in range(num_frames):
        img = np.zeros((height, width, 3), dtype=np.uint8)
        # Background gradient
        img[:, :, 0] = 50
        img[:, :, 1] = 60
        img[:, :, 2] = 55
        # Simulate moving rectangle (car)
        x_car = int((i * 15) % (width - 200))
        cv2.rectangle(img, (x_car, 300), (x_car + 200, 500), (0, 165, 255), -1)
        # Simulate moving rectangle (pedestrian)
        x_ped = int((width - 100 - i * 8) % (width - 100))
        cv2.rectangle(img, (x_ped, 250), (x_ped + 60, 480), (255, 255, 255), -1)
        frames.append(img)
    return frames


def load_video_frames(video_path: str, max_frames: int = 100) -> list[np.ndarray]:
    """Loads up to max_frames from a video file."""
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise RuntimeError(f"Impossible d'ouvrir la vidéo: {video_path}")
    frames = []
    count = 0
    while count < max_frames:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
        count += 1
    cap.release()
    return frames


def run_benchmark_mode(
    name: str, runner_fn, frames: list[np.ndarray], warmup: int = 10
) -> dict:
    """Runs a benchmark runner function over frames and records metrics."""
    # Warmup
    for f in frames[:warmup]:
        runner_fn(f)

    process = psutil.Process() if psutil else None

    times = []
    t_start = time.perf_counter()

    for f in frames[warmup:]:
        t0 = time.perf_counter()
        runner_fn(f)
        times.append(time.perf_counter() - t0)

    total_time = time.perf_counter() - t_start
    num_processed = len(frames) - warmup
    fps = num_processed / total_time if total_time > 0 else 0.0
    ms_per_frame = (np.mean(times) * 1000) if times else 0.0
    p95_ms = (np.percentile(times, 95) * 1000) if times else 0.0

    mem_after = process.memory_info().rss / (1024 * 1024) if process else 0.0
    cpu_percent = process.cpu_percent(interval=None) if process else 0.0

    return {
        "mode": name,
        "fps": round(fps, 2),
        "ms_mean": round(ms_per_frame, 2),
        "ms_p95": round(p95_ms, 2),
        "cpu_pct": round(cpu_percent, 1),
        "ram_mb": round(mem_after, 1),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Benchmark FPS et ressources pour le nœud fog-edge"
    )
    parser.add_argument(
        "--video", type=str, default="", help="Chemin vers une vidéo d'évaluation"
    )
    parser.add_argument(
        "--frames", type=int, default=80, help="Nombre d'images pour le test"
    )
    parser.add_argument(
        "--update-readme", action="store_true", help="Mettre à jour eval/README.md"
    )
    args = parser.parse_args()

    print("=== Démarrage du benchmark fog-edge ===")
    if args.video and os.path.exists(args.video):
        print(f"Chargement des images depuis la vidéo: {args.video}")
        frames = load_video_frames(args.video, max_frames=args.frames)
    else:
        print(
            "Aucune vidéo fournie ou fichier inexistant -> génération de frames synthétiques"
        )
        frames = generate_synthetic_frames(num_frames=args.frames)

    print(
        f"Nombre d'images prêtes : {len(frames)} (résolution {frames[0].shape[1]}x{frames[0].shape[0]})"
    )

    print("\nChargement des modèles YOLO...")
    model_det = YOLO("yolov8n.pt")
    model_pose = YOLO("yolov8n-pose.pt")
    tracker_cfg = (
        "config/bytetrack.yaml"
        if os.path.exists("config/bytetrack.yaml")
        else "bytetrack.yaml"
    )

    results = []

    # 1a. Détection 640
    print("\n[1/5] Test Détection seule (imgsz=640)...")
    res1 = run_benchmark_mode(
        "Détection seule (640px)",
        lambda f: model_det(
            f, imgsz=640, conf=0.4, classes=[0, 2, 3, 5, 7], verbose=False
        ),
        frames,
    )
    results.append(res1)

    # 1b. Détection 320
    print("[2/5] Test Détection seule (imgsz=320)...")
    res2 = run_benchmark_mode(
        "Détection seule (320px)",
        lambda f: model_det(
            f, imgsz=320, conf=0.4, classes=[0, 2, 3, 5, 7], verbose=False
        ),
        frames,
    )
    results.append(res2)

    # 2. Détection + ByteTrack
    print("[3/5] Test Détection + ByteTrack...")
    res3 = run_benchmark_mode(
        "Détection + ByteTrack",
        lambda f: model_det.track(
            f,
            imgsz=640,
            conf=0.4,
            persist=True,
            tracker=tracker_cfg,
            classes=[0, 2, 3, 5, 7],
            verbose=False,
        ),
        frames,
    )
    results.append(res3)

    # 3. Pose seule
    print("[4/5] Test Pose seule (imgsz=640)...")
    res4 = run_benchmark_mode(
        "Pose seule (640px)",
        lambda f: model_pose(f, imgsz=640, conf=0.4, verbose=False),
        frames,
    )
    results.append(res4)

    # 4. Pire cas : Détection + Tracking + Pose
    print("[5/5] Test Pire Cas : Détection + Tracking + Pose...")

    def worst_case_runner(f):
        model_det.track(
            f,
            imgsz=640,
            conf=0.4,
            persist=True,
            tracker=tracker_cfg,
            classes=[0, 2, 3, 5, 7],
            verbose=False,
        )
        model_pose(f, imgsz=640, conf=0.4, verbose=False)

    res5 = run_benchmark_mode(
        "Détection + Tracking + Pose (pire cas)", worst_case_runner, frames
    )
    results.append(res5)

    # Affichage du tableau formaté
    header = "| Mode | Images/s (FPS) | Latence moy (ms) | P95 (ms) | RAM (Mo) |"
    sep = "|---|---|---|---|---|"
    lines = [header, sep]
    for r in results:
        lines.append(
            f"| {r['mode']} | **{r['fps']}** | {r['ms_mean']} | {r['ms_p95']} | {r['ram_mb']} |"
        )

    table_md = "\n".join(lines)
    print("\n=== RÉSULTATS DU BENCHMARK ===")
    print(table_md)

    # Recommandation selon plan
    worst_fps = res5["fps"]
    print("\n--- Décision ADR-001 (Placement de la Pose) ---")
    if worst_fps >= 3.0:
        print(
            f"✅ Pire cas = {worst_fps} FPS (>= 3.0 FPS) : La pose reste sur le nœud Edge sur déclenchement."
        )
    else:
        print(
            f"⚠️ Pire cas = {worst_fps} FPS (< 3.0 FPS) : Repli recommandé vers le Hub pour l'estimation de pose."
        )

    return results


if __name__ == "__main__":
    main()
