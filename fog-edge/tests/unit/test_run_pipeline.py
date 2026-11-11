"""Boucle d'une caméra (run_pipeline / run_camera) avec des adaptateurs factices."""

import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Optional, Sequence

import pytest

from fog_edge.adapters.fakes import FakeMetricsCollector
from fog_edge.config import EdgeConfig
from fog_edge.domain.detection import BBox, Frame, Track
from fog_edge.main import (
    EXIT_OK,
    EXIT_RUNTIME_ERROR,
    EXIT_STARTUP_ERROR,
    CameraPipeline,
    run_camera,
    run_pipeline,
)

TRACK = Track(track_id=7, label="person", bbox=BBox(10, 10, 50, 90), confidence=0.9)


class ListSource:
    def __init__(self, count: int, log: list[str]) -> None:
        self.count = count
        self.log = log
        self.stopped = False

    def frames(self) -> Iterator[Frame]:
        for index in range(1, self.count + 1):
            self.log.append(f"frame-{index}")
            yield Frame(
                image=None, timestamp=datetime.now(timezone.utc), frame_index=index
            )

    def stop(self) -> None:
        self.stopped = True


class FakePublisher:
    def __init__(self, reachable: bool = True) -> None:
        self.reachable = reachable
        self.connected_calls = 0
        self.disconnected = False

    def connect(self) -> None:
        self.connected_calls += 1

    def wait_until_connected(self, timeout_s: float) -> bool:
        return self.reachable

    @property
    def is_connected(self) -> bool:
        return self.reachable

    def set_fps_estimate(self, fps: float) -> None:
        pass

    def disconnect(self) -> None:
        self.disconnected = True


class CountingProcess:
    def __init__(self, fail_at: Optional[int] = None) -> None:
        self.frames: list[int] = []
        self.fail_at = fail_at

    def execute(self, frame: Frame) -> Sequence[Track]:
        if frame.frame_index == self.fail_at:
            raise RuntimeError("YOLO a planté")
        self.frames.append(frame.frame_index)
        return [TRACK]


class RecordingBarrier:
    def __init__(self, log: list[str], broken: bool = False) -> None:
        self.log = log
        self.broken = broken
        self.aborted = False

    def wait(self, timeout: Optional[float] = None) -> int:
        self.log.append("barrier")
        if self.broken:
            raise threading.BrokenBarrierError
        return 0

    def abort(self) -> None:
        self.aborted = True


def a_pipeline(
    count: int = 3, log: Optional[list[str]] = None, **kwargs: Any
) -> CameraPipeline:
    return CameraPipeline(
        camera_id="cam-01",
        video_source=ListSource(count, log if log is not None else []),
        publisher=kwargs.pop("publisher", FakePublisher()),
        process_frame=kwargs.pop("process", CountingProcess()),
        metrics=FakeMetricsCollector(),
    )


def test_processes_every_frame_and_ends_normally_at_the_end_of_the_video() -> None:
    pipeline = a_pipeline(count=3)

    assert run_pipeline(pipeline, mqtt_wait_s=0) == EXIT_OK

    assert pipeline.process_frame.frames == [1, 2, 3]
    assert pipeline.publisher.connected_calls == 1
    assert pipeline.publisher.disconnected
    assert pipeline.video_source.stopped


def test_waits_for_the_other_cameras_before_reading_the_first_frame() -> None:
    log: list[str] = []
    pipeline = a_pipeline(count=2, log=log)

    run_pipeline(pipeline, start_barrier=RecordingBarrier(log), mqtt_wait_s=0)

    assert log == ["barrier", "frame-1", "frame-2"]


def test_starts_alone_when_another_camera_failed_to_start() -> None:
    pipeline = a_pipeline(count=2)

    code = run_pipeline(
        pipeline, start_barrier=RecordingBarrier([], broken=True), mqtt_wait_s=0
    )

    assert code == EXIT_OK
    assert pipeline.process_frame.frames == [1, 2]


def test_keeps_detecting_when_the_broker_is_unreachable() -> None:
    pipeline = a_pipeline(count=3, publisher=FakePublisher(reachable=False))

    assert run_pipeline(pipeline, mqtt_wait_s=0) == EXIT_OK
    assert pipeline.process_frame.frames == [1, 2, 3]


def test_stops_when_asked() -> None:
    stop = threading.Event()
    stop.set()
    pipeline = a_pipeline(count=5)

    assert run_pipeline(pipeline, stop_event=stop, mqtt_wait_s=0) == EXIT_OK
    assert pipeline.process_frame.frames == []
    assert pipeline.publisher.disconnected


def test_stops_when_the_window_is_closed() -> None:
    class ClosingDisplay:
        shown = 0
        closed = False

        def show(self, frame: Frame, tracks: Sequence[Track], fps: float) -> bool:
            self.shown += 1
            return self.shown < 2

        def close(self) -> None:
            self.closed = True

    display = ClosingDisplay()
    pipeline = a_pipeline(count=5)

    run_pipeline(pipeline, display=display, mqtt_wait_s=0)

    assert pipeline.process_frame.frames == [1, 2]
    assert display.closed


def test_a_crash_returns_an_error_and_still_disconnects() -> None:
    pipeline = a_pipeline(count=5, process=CountingProcess(fail_at=2))

    assert run_pipeline(pipeline, mqtt_wait_s=0) == EXIT_RUNTIME_ERROR
    assert pipeline.publisher.disconnected


def test_a_missing_video_fails_fast_and_releases_the_other_cameras(
    tmp_path: Path,
) -> None:
    pytest.importorskip("cv2")
    barrier = RecordingBarrier([])
    config = EdgeConfig(
        site="parking-nord",
        camera_id="cam-01",
        fog_node="edge-1",
        source=f"file:{tmp_path / 'cam01.mp4'}",
        outbox_path=str(tmp_path / "outbox.db"),
    )

    assert run_camera(config, start_barrier=barrier) == EXIT_STARTUP_ERROR
    assert barrier.aborted
