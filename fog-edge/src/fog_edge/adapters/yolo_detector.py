"""YOLOv8n object detection adapter."""

from fog_edge.adapters.yolo_tracker import COCO_CLASSES_MAP, YoloTracker

YOLODetector = YoloTracker

__all__ = ["COCO_CLASSES_MAP", "YOLODetector", "YoloTracker"]

