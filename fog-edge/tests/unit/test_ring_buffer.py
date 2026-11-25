"""Unit tests for compressed rolling ring buffer."""

from datetime import datetime, timedelta, timezone

from fog_edge.domain.ring_buffer import RingBuffer


def test_ring_buffer_push_and_eviction():
    rb = RingBuffer(max_seconds=10.0, max_frames=20)
    t0 = datetime(2026, 11, 20, 12, 0, 0, tzinfo=timezone.utc)

    # Push 15 frames spanning 15 seconds (1 per second)
    for i in range(15):
        ts = t0 + timedelta(seconds=i)
        rb.push(timestamp=ts, jpeg_bytes=b"dummy_jpeg_bytes", frame_index=i)

    # Oldest frames beyond 10s should have been evicted
    assert rb.count <= 11
    assert rb.duration_seconds <= 10.5
    # Latest frame index should be 14
    all_f = rb.get_all_frames()
    assert all_f[-1].frame_index == 14
    # Oldest retained frame should be at least frame 4 or 5
    assert all_f[0].frame_index >= 4


def test_ring_buffer_get_frames_in_range():
    rb = RingBuffer(max_seconds=20.0, max_frames=100)
    t0 = datetime(2026, 11, 20, 12, 0, 0, tzinfo=timezone.utc)

    for i in range(10):
        rb.push(
            timestamp=t0 + timedelta(seconds=i), jpeg_bytes=b"sample", frame_index=i
        )

    # Query from second 3 to 6
    sub_frames = rb.get_frames_in_range(
        t0 + timedelta(seconds=3), t0 + timedelta(seconds=6)
    )
    indices = [f.frame_index for f in sub_frames]
    assert indices == [3, 4, 5, 6]


def test_ring_buffer_last_n_seconds():
    rb = RingBuffer(max_seconds=20.0, max_frames=100)
    t0 = datetime(2026, 11, 20, 12, 0, 0, tzinfo=timezone.utc)

    for i in range(10):
        rb.push(
            timestamp=t0 + timedelta(seconds=i), jpeg_bytes=b"sample", frame_index=i
        )

    # Last 3 seconds (indices 7, 8, 9)
    last_frames = rb.get_last_n_seconds(3.0)
    assert len(last_frames) == 4  # 9, 8, 7, 6 depending on edge inclusive


def test_ring_buffer_size_bytes():
    rb = RingBuffer(max_seconds=10.0, max_frames=10)
    t0 = datetime(2026, 11, 20, 12, 0, 0, tzinfo=timezone.utc)
    rb.push(timestamp=t0, jpeg_bytes=b"12345", frame_index=0)
    rb.push(timestamp=t0 + timedelta(seconds=1), jpeg_bytes=b"12345", frame_index=1)
    assert rb.size_bytes == 10
