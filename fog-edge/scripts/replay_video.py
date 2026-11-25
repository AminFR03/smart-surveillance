#!/usr/bin/env python3
"""Script to replay a recorded video file in a continuous loop to simulate a live camera feed.

Supports:
- Loop indefinitely or fixed number of iterations
- Regulated FPS output matching real-time surveillance cameras
- Display output via OpenCV window (optional)
- Useful for testing the entire edge pipeline and hub integration
"""

import argparse
import sys
import time
from pathlib import Path

try:
    import cv2
except ImportError:
    print(
        "Erreur : OpenCV n'est pas installé. Lancez 'pip install opencv-python-headless' ou 'opencv-python'."
    )
    sys.exit(1)


def replay_video(
    video_path: str,
    target_fps: float = 5.0,
    loop: bool = True,
    display: bool = False,
    max_frames: int = 0,
) -> None:
    if not Path(video_path).is_file():
        print(f"Fichier vidéo introuvable : {video_path}")
        sys.exit(1)

    frame_interval = 1.0 / target_fps if target_fps > 0 else 0.0
    iteration = 0
    total_frames = 0

    print(f"Démarrage de la relecture de : {video_path}")
    print(
        f"FPS cible : {target_fps} (intervalle : {frame_interval:.3f} s), Boucle : {loop}"
    )

    try:
        while True:
            cap = cv2.VideoCapture(video_path)
            if not cap.isOpened():
                print(f"Impossible d'ouvrir le fichier : {video_path}")
                break

            iteration += 1
            frame_idx = 0

            while True:
                t_start = time.perf_counter()
                ret, frame = cap.read()
                if not ret:
                    break

                frame_idx += 1
                total_frames += 1

                # Display if requested
                if display:
                    info_text = (
                        f"Iter: {iteration} | Frame: {frame_idx} | FPS: {target_fps}"
                    )
                    cv2.putText(
                        frame,
                        info_text,
                        (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        1,
                        (0, 255, 0),
                        2,
                    )
                    cv2.imshow("Camera Replay Simulator", frame)
                    if cv2.waitKey(1) & 0xFF == ord("q"):
                        print("Arrêt demandé par l'utilisateur.")
                        cap.release()
                        if display:
                            cv2.destroyAllWindows()
                        return

                if max_frames > 0 and total_frames >= max_frames:
                    print(f"Nombre maximum d'images atteint ({max_frames}).")
                    cap.release()
                    return

                # Regulate playback speed
                elapsed = time.perf_counter() - t_start
                sleep_time = frame_interval - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)

            cap.release()
            print(f"Fin de la passe #{iteration} ({frame_idx} images rejouées).")

            if not loop:
                break

    except KeyboardInterrupt:
        print("\nRelecture interrompue par l'utilisateur.")
    finally:
        if display:
            cv2.destroyAllWindows()


def main():
    parser = argparse.ArgumentParser(
        description="Rejoue une vidéo pour simuler une caméra de parking"
    )
    parser.add_argument(
        "--video", type=str, required=True, help="Chemin vers le fichier vidéo MP4/AVI"
    )
    parser.add_argument(
        "--fps", type=float, default=5.0, help="Cadence de diffusion (défaut: 5.0 FPS)"
    )
    parser.add_argument(
        "--no-loop", action="store_true", help="Ne pas boucler indéfiniment"
    )
    parser.add_argument(
        "--display", action="store_true", help="Afficher la fenêtre OpenCV"
    )
    parser.add_argument(
        "--max-frames", type=int, default=0, help="Arrêt après N images (0 = infini)"
    )
    args = parser.parse_args()

    replay_video(
        video_path=args.video,
        target_fps=args.fps,
        loop=not args.no_loop,
        display=args.display,
        max_frames=args.max_frames,
    )


if __name__ == "__main__":
    main()
