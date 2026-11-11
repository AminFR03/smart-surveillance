"""Flux MJPEG d'une caméra pour le tableau de bord (vrai serveur HTTP sur un port libre)."""

import http.client
import json
from collections.abc import Iterator
from datetime import datetime, timezone

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")

from fog_edge.adapters.mjpeg_stream import MjpegStream  # noqa: E402
from fog_edge.adapters.opencv_display import MultiDisplay, annotate  # noqa: E402
from fog_edge.domain.detection import BBox, Frame, Track  # noqa: E402

PERSON = Track(track_id=7, label="person", bbox=BBox(10, 10, 60, 90), confidence=0.9)


def a_frame(width: int = 320, height: int = 180) -> Frame:
    return Frame(
        image=np.zeros((height, width, 3), dtype=np.uint8),
        timestamp=datetime.now(timezone.utc),
        frame_index=1,
    )


@pytest.fixture
def stream() -> Iterator[MjpegStream]:
    server = MjpegStream("cam-01", port=0)  # port 0 : le système choisit un port libre
    yield server
    server.close()


def get(stream: MjpegStream, path: str) -> http.client.HTTPResponse:
    connection = http.client.HTTPConnection("127.0.0.1", stream.port, timeout=5)
    connection.request("GET", path)
    return connection.getresponse()


def test_health_reports_no_frame_before_the_video_starts(stream: MjpegStream) -> None:
    response = get(stream, "/health")

    assert response.status == 200
    assert response.getheader("Access-Control-Allow-Origin") == "*"
    assert json.loads(response.read()) == {
        "camera_id": "cam-01",
        "frames": 0,
        "fps": 0.0,
    }


def test_snapshot_is_the_last_annotated_frame(stream: MjpegStream) -> None:
    assert get(stream, "/snapshot.jpg").status == 503

    assert stream.show(a_frame(), [PERSON], fps=4.8) is True
    response = get(stream, "/snapshot.jpg")

    assert response.status == 200
    assert response.getheader("Content-Type") == "image/jpeg"
    assert response.read().startswith(b"\xff\xd8\xff")
    assert json.loads(get(stream, "/health").read())["frames"] == 1


def test_stream_sends_multipart_jpeg_frames(stream: MjpegStream) -> None:
    stream.show(a_frame(), [PERSON], fps=5.0)
    response = get(stream, "/stream.mjpg")

    assert (
        response.getheader("Content-Type")
        == "multipart/x-mixed-replace; boundary=frame"
    )
    head = response.read(200)
    assert head.startswith(b"--frame\r\nContent-Type: image/jpeg\r\n")
    assert b"\r\n\r\n\xff\xd8\xff" in head


def test_large_frames_are_reduced_for_the_browser(stream: MjpegStream) -> None:
    stream.show(a_frame(width=1920, height=1080), [], fps=5.0)

    jpeg = get(stream, "/snapshot.jpg").read()
    image = cv2.imdecode(np.frombuffer(jpeg, dtype=np.uint8), cv2.IMREAD_COLOR)
    assert image.shape[1] == 960


def test_unknown_paths_are_404(stream: MjpegStream) -> None:
    assert get(stream, "/admin").status == 404


def test_close_stops_the_server() -> None:
    stream = MjpegStream("cam-02", port=0)
    port = stream.port

    stream.close()

    with pytest.raises(OSError):
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
        connection.request("GET", "/health")
        connection.getresponse()


def test_annotate_draws_the_tracks_without_touching_the_original() -> None:
    frame = a_frame()

    drawn = annotate(frame.image, [PERSON], "cam-01", 5.0)

    assert drawn.any()
    assert not frame.image.any()


def test_multi_display_shows_everywhere_and_stops_if_one_asks() -> None:
    class Recorder:
        def __init__(self, answer: bool) -> None:
            self.answer, self.shown, self.closed = answer, 0, False

        def show(self, frame: Frame, tracks: object, fps: float) -> bool:
            self.shown += 1
            return self.answer

        def close(self) -> None:
            self.closed = True

    window, stream = Recorder(False), Recorder(True)
    multi = MultiDisplay([window, stream])

    assert multi.show(a_frame(), [], 5.0) is False
    multi.close()

    assert (window.shown, stream.shown) == (1, 1)
    assert window.closed and stream.closed
