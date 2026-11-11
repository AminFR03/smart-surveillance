"""YOLOv8n + ByteTrack object tracking adapter."""

import logging
from typing import Sequence
from fog_edge.domain.detection import BBox, Frame, Label, Track
from fog_edge.domain.ports import Tracker

logger = logging.getLogger(__name__)

try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None  # type: ignore

COCO_CLASSES_MAP: dict[int, Label] = {
    0: "person",
    2: "car",
    3: "motorcycle",
    5: "bus",
    7: "truck",
}


class YoloTracker:
    """Ultralytics YOLOv8 multi-object detector and ByteTrack association adapter."""

    def __init__(
        self,
        model_path: str = "models/yolov8n.pt",
        tracker_config: str = "config/bytetrack.yaml",
        confidence: float = 0.4,
        input_size: int = 640,
    ) -> None:
        if YOLO is None:
            raise RuntimeError("Ultralytics package is required for YoloTracker.")

        self.model_path = model_path
        self.tracker_config = tracker_config
        self.confidence = confidence
        self.input_size = input_size

        logger.info("Chargement du modèle de détection YOLO : %s", model_path)
        self.model = YOLO(model_path)
        self.tracked_classes = list(COCO_CLASSES_MAP.keys())

    def update(self, frame: Frame) -> Sequence[Track]:
        """Runs tracking on the provided frame image and returns persistent tracks."""
        if frame.image is None:
            return []

        results = self.model.track(
            source=frame.image,
            persist=True,
            tracker=self.tracker_config,
            classes=self.tracked_classes,
            conf=self.confidence,
            imgsz=self.input_size,
            verbose=False,
        )

        tracks: list[Track] = []
        if not results:
            return tracks

        res = results[0]
        boxes = res.boxes
        if boxes is None or len(boxes) == 0:
            return tracks

        for box in boxes:
            # Check if tracker assigned an ID
            track_id_tensor = box.id
            if track_id_tensor is None:
                continue

            track_id = int(track_id_tensor.item())
            cls_idx = int(box.cls.item())
            label = COCO_CLASSES_MAP.get(cls_idx, "person")
            conf = float(box.conf.item())

            xyxy = box.xyxy[0].tolist()
            bbox = BBox(x1=float(xyxy[0]), y1=float(xyxy[1]), x2=float(xyxy[2]), y2=float(xyxy[3]))

            tracks.append(
                Track(
                    track_id=track_id,
                    label=label,
                    bbox=bbox,
                    confidence=conf,
                )
            )

        return tracks

