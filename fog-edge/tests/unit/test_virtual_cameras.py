"""Les 3 caméras virtuelles : configuration, démarrage synchronisé et arrêt propre."""

import re
import threading
import time
from multiprocessing.synchronize import Barrier, Event
from pathlib import Path

import pytest

from fog_edge.virtual_cameras import (
    CAMERAS,
    FOG_EDGE_DIR,
    SimulationOptions,
    config_for,
    launch_cameras,
    parse_options,
    threads_per_camera,
)

CONTRACT_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


# --- Corps de processus factices (au niveau du module : le mode spawn doit les importer) ---


def records_start_time(
    camera_id: str, options: SimulationOptions, barrier: Barrier, stop: Event
) -> int:
    barrier.wait(timeout=30)
    (Path(options.videos_dir) / f"{camera_id}.start").write_text(repr(time.time()))
    return 0


def fails_before_the_barrier(
    camera_id: str, options: SimulationOptions, barrier: Barrier, stop: Event
) -> int:
    if camera_id == "cam-02":
        barrier.abort()  # comme run_camera quand la vidéo est introuvable
        return 2
    try:
        barrier.wait(timeout=30)
    except threading.BrokenBarrierError:
        pass
    return 0


def runs_until_stopped(
    camera_id: str, options: SimulationOptions, barrier: Barrier, stop: Event
) -> int:
    barrier.wait(timeout=30)
    while not stop.wait(0.05):
        pass
    return 0


# --- Configuration ---


def test_three_independent_cameras() -> None:
    cameras = list(CAMERAS.values())

    assert [c.camera_id for c in cameras] == ["cam-01", "cam-02", "cam-03"]
    assert [c.video_file for c in cameras] == ["cam01.mp4", "cam02.mp4", "cam03.mp4"]
    assert len({c.fog_node for c in cameras}) == 3
    assert len({c.metrics_port for c in cameras}) == 3


@pytest.mark.parametrize("camera_id", list(CAMERAS))
def test_camera_ids_respect_the_contract(camera_id: str) -> None:
    assert CONTRACT_IDENTIFIER.match(camera_id)


@pytest.mark.parametrize("camera_id", list(CAMERAS))
def test_each_camera_uses_its_own_video_zones_and_outbox(
    camera_id: str, tmp_path: Path
) -> None:
    config = config_for(CAMERAS[camera_id], SimulationOptions(videos_dir=tmp_path))

    assert config.source == f"file:{tmp_path / CAMERAS[camera_id].video_file}"
    assert Path(config.zones_file).is_file()
    assert Path(config.tracker_config).is_file()
    node = CAMERAS[camera_id].fog_node
    assert Path(config.outbox_path).name == f"outbox-{camera_id}-{node}.db"
    assert config.fog_node == node
    assert config.pose_enabled is False
    assert config.camera_id == camera_id


def test_a_camera_taken_over_reports_the_node_that_runs_it(tmp_path: Path) -> None:
    options = SimulationOptions(videos_dir=tmp_path, node_id="edge-3")

    config = config_for(CAMERAS["cam-02"], options)

    assert config.fog_node == "edge-3"
    assert Path(config.outbox_path).name == "outbox-cam-02-edge-3.db"


def test_default_videos_folder_is_eval_videos() -> None:
    assert SimulationOptions().videos_dir == FOG_EDGE_DIR.parent / "eval" / "videos"


# --- Processus ---


def test_the_three_cameras_start_at_the_same_moment(tmp_path: Path) -> None:
    code = launch_cameras(
        list(CAMERAS), SimulationOptions(videos_dir=tmp_path), target=records_start_time
    )

    starts = [
        float((tmp_path / f"{camera_id}.start").read_text()) for camera_id in CAMERAS
    ]
    assert code == 0
    assert max(starts) - min(starts) < 0.5


def test_a_camera_that_cannot_start_does_not_block_the_others(tmp_path: Path) -> None:
    started = time.monotonic()

    code = launch_cameras(
        list(CAMERAS),
        SimulationOptions(videos_dir=tmp_path),
        target=fails_before_the_barrier,
    )

    assert code == 1
    assert time.monotonic() - started < 25


def test_stop_request_ends_every_camera_cleanly(tmp_path: Path) -> None:
    import multiprocessing

    stop = multiprocessing.get_context("spawn").Event()
    threading.Timer(3.0, stop.set).start()
    started = time.monotonic()

    code = launch_cameras(
        list(CAMERAS),
        SimulationOptions(videos_dir=tmp_path),
        target=runs_until_stopped,
        stop_event=stop,
    )

    assert code == 0
    assert time.monotonic() - started < 20


@pytest.mark.parametrize(
    ("cameras", "cpus", "expected"), [(3, 12, 4), (3, 4, 1), (3, 2, 1), (1, 8, 8)]
)
def test_cpu_cores_are_shared_between_cameras(
    cameras: int, cpus: int, expected: int
) -> None:
    assert threads_per_camera(cameras, cpu_count=cpus) == expected


def test_all_three_cameras_by_default() -> None:
    assert parse_options([]).cameras == ("cam-01", "cam-02", "cam-03")


def test_a_subset_of_cameras_can_be_launched() -> None:
    options = parse_options(["--cameras", "cam-01", "cam-02", "cam-01"])

    assert options.cameras == ("cam-01", "cam-02")


def test_an_unknown_camera_is_refused() -> None:
    with pytest.raises(SystemExit):
        parse_options(["--cameras", "cam-09"])


def test_pose_is_off_by_default_and_can_be_enabled(tmp_path: Path) -> None:
    camera = CAMERAS["cam-01"]

    assert config_for(camera, parse_options([])).pose_enabled is False
    config = config_for(camera, parse_options(["--pose"]))
    assert config.pose_enabled is True
    assert Path(config.model_pose_path).name == "yolov8n-pose.pt"


def test_each_camera_streams_on_its_own_port() -> None:
    assert [c.stream_port for c in CAMERAS.values()] == [8101, 8102, 8103]


def test_cameras_go_to_the_dashboard_by_default_without_windows() -> None:
    options = parse_options([])

    assert options.stream is True
    assert options.display is False
    assert options.stream_host == "127.0.0.1"


def test_windows_and_stream_can_be_switched() -> None:
    options = parse_options(["--windows", "--no-stream", "--stream-host", "0.0.0.0"])

    assert options.display is True
    assert options.stream is False
    assert options.stream_host == "0.0.0.0"
    assert parse_options(["--no-display"]).display is False  # ancien nom accepté
