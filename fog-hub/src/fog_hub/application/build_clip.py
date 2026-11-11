"""Application use case: request a video clip from an edge node."""

from datetime import datetime
from fog_hub.domain.ports import ClipRequester


def request_clip_from_edge(
    requester: ClipRequester,
    site: str,
    camera_id: str,
    event_id: str,
    detected_at: datetime,
) -> None:
    """Sends a clip-request to the edge node that captured the event.

    The edge node will export 10 s before + 10 s after the detected_at timestamp
    from its ring buffer and push the clip via PUT /alerts/{id}/clip.
    """
    requester.request_clip(
        site=site,
        camera_id=camera_id,
        event_id=event_id,
        detected_at=detected_at,
    )

