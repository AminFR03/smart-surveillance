"""ByteTrack association and tracking adapter."""

from fog_edge.adapters.yolo_tracker import COCO_CLASSES_MAP, YoloTracker

ByteTrackTracker = YoloTracker

__all__ = ["ByteTrackTracker", "COCO_CLASSES_MAP", "YoloTracker"]

