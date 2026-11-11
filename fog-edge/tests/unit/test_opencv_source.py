"""OpenCVSource rejoue un fichier comme une caméra en direct (vraie vitesse, images perdues si en retard)."""

import time
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from fog_edge.adapters.opencv_source import OpenCVSource, VideoSourceError  # noqa: E402

VIDEO_FPS = 30
DURATION_S = 1.0


def make_video(path: Path, seconds: float = DURATION_S, fps: int = VIDEO_FPS) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (64, 48))
    for index in range(int(seconds * fps)):
        image = np.zeros((48, 64, 3), dtype=np.uint8)
        image[:, index % 64] = 255
        writer.write(image)
    writer.release()
    return path


@pytest.fixture
def video(tmp_path: Path) -> Path:
    return make_video(tmp_path / "cam.mp4")


def test_check_rejects_a_missing_video(tmp_path: Path) -> None:
    with pytest.raises(VideoSourceError, match="introuvable"):
        OpenCVSource(f"file:{tmp_path / 'absente.mp4'}").check()


def test_check_rejects_a_file_that_is_not_a_video(tmp_path: Path) -> None:
    bad = tmp_path / "notes.mp4"
    bad.write_text("pas une vidéo")

    with pytest.raises(VideoSourceError):
        OpenCVSource(f"file:{bad}").check()


def test_check_accepts_a_readable_video(video: Path) -> None:
    OpenCVSource(f"file:{video}").check()


def test_plays_at_real_speed_and_samples_at_the_fps_limit(video: Path) -> None:
    source = OpenCVSource(f"file:{video}", fps_limit=10)

    started = time.perf_counter()
    frames = list(source.frames())
    elapsed = time.perf_counter() - started

    assert 9 <= len(frames) <= 11
    assert 0.8 <= elapsed <= 1.6  # 1 s de vidéo dure environ 1 s, pas moins
    assert [f.frame_index for f in frames] == list(range(1, len(frames) + 1))
    assert all(f.timestamp.tzinfo is not None for f in frames)


def test_drops_frames_when_processing_is_slower_than_real_time(video: Path) -> None:
    source = OpenCVSource(f"file:{video}", fps_limit=10)

    started = time.perf_counter()
    count = 0
    for _ in source.frames():
        count += 1
        time.sleep(0.25)  # traitement trop lent pour 10 i/s
    elapsed = time.perf_counter() - started

    assert count <= 6
    assert elapsed <= 1.8  # la vidéo ne prend pas de retard sur l'horloge


def test_loops_when_asked(video: Path) -> None:
    source = OpenCVSource(f"file:{video}", fps_limit=30, loop=True)

    frames = []
    for frame in source.frames():
        frames.append(frame)
        if len(frames) == 40:  # plus que les 30 images d'une passe
            source.stop()

    assert len(frames) == 40


def test_stop_interrupts_the_wait_quickly(tmp_path: Path) -> None:
    long_video = make_video(tmp_path / "long.mp4", seconds=5, fps=2)
    source = OpenCVSource(f"file:{long_video}", fps_limit=1)
    frames = source.frames()
    next(frames)

    started = time.perf_counter()
    source.stop()
    remaining = list(frames)

    assert remaining == []
    assert time.perf_counter() - started < 0.5
