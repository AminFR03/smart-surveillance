"""YOLOv8n-pose estimator adapter for human keypoint extraction."""

import logging
from typing import Any, Sequence

from fog_edge.domain.detection import BBox, Frame, KeyPoint, Pose, Track

logger = logging.getLogger(__name__)

try:
    from ultralytics.models import YOLO
except ImportError:
    YOLO = None  # type: ignore


class YoloPoseEstimator:
    """Ultralytics YOLOv8-pose adapter associating 17 keypoints to active tracks."""

    def __init__(
        self,
        model_path: str = "models/yolov8n-pose.pt",
        confidence: float = 0.4,
        input_size: int = 640,
    ) -> None:
        if YOLO is None:
            raise RuntimeError("Ultralytics package is required for YoloPoseEstimator.")

        self.model_path = model_path
        self.confidence = confidence
        self.input_size = input_size

        logger.info("Chargement du modèle de pose YOLO : %s", model_path)
        self.model = YOLO(model_path)

    def warmup(self) -> None:
        """First inference initialises PyTorch: do it before the video starts."""
        import numpy as np

        blank = np.zeros((self.input_size, self.input_size, 3), dtype=np.uint8)
        self.model(source=blank, imgsz=self.input_size, verbose=False)

    def estimate(self, frame: Frame, tracks: Sequence[Track]) -> dict[int, Pose]:
        """Runs pose inference and associates estimated skeletons with matching person tracks."""
        if frame.image is None or not tracks:
            return {}

        person_tracks = [t for t in tracks if t.label == "person"]
        if not person_tracks:
            return {}

        results: list[Any] = list(
            self.model(
                source=frame.image,
                conf=self.confidence,
                imgsz=self.input_size,
                verbose=False,
            )
        )

        if not results or results[0].keypoints is None:
            return {}

        res = results[0]
        detected_boxes = res.boxes
        keypoints_tensor = res.keypoints.data  # shape (N, 17, 3)

        if detected_boxes is None or len(detected_boxes) == 0:
            return {}

        pose_by_track: dict[int, Pose] = {}

        # Associate each detected pose with the person track having the highest IoU
        for i, box in enumerate(detected_boxes):
            xyxy = box.xyxy[0].tolist()
            det_bbox = BBox(
                x1=float(xyxy[0]),
                y1=float(xyxy[1]),
                x2=float(xyxy[2]),
                y2=float(xyxy[3]),
            )

            # Find matching person track with maximum IoU
            best_track = None
            best_iou = 0.3  # minimal overlap threshold

            for t in person_tracks:
                iou = det_bbox.iou(t.bbox)
                if iou > best_iou:
                    best_iou = iou
                    best_track = t

            if best_track is not None and best_track.track_id not in pose_by_track:
                # Extract 17 keypoints
                kps_raw = keypoints_tensor[i].tolist()
                kps = tuple(
                    KeyPoint(
                        x=float(k[0]),
                        y=float(k[1]),
                        confidence=float(k[2]) if len(k) > 2 else 1.0,
                    )
                    for k in kps_raw
                )

                if len(kps) == 17:
                    pose_by_track[best_track.track_id] = Pose(
                        keypoints=kps,
                        track_id=best_track.track_id,
                    )

        return pose_by_track
