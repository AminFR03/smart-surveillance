"""Domain entities and value objects for object detection and pose estimation."""

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

Label = Literal["person", "car", "truck", "motorcycle", "bus"]


@dataclass(frozen=True)
class BBox:
    """Bounding box in normalized or pixel image coordinates [x1, y1, x2, y2]."""

    x1: float
    y1: float
    x2: float
    y2: float

    def __post_init__(self) -> None:
        if self.x2 < self.x1 or self.y2 < self.y1:
            raise ValueError(
                f"Invalid BBox dimensions: ({self.x1}, {self.y1}) to ({self.x2}, {self.y2})"
            )

    @property
    def width(self) -> float:
        return self.x2 - self.x1

    @property
    def height(self) -> float:
        return self.y2 - self.y1

    @property
    def area(self) -> float:
        return self.width * self.height

    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2.0, (self.y1 + self.y2) / 2.0)

    @property
    def bottom_center(self) -> tuple[float, float]:
        """Base center of the bounding box (representative of ground contact / feet)."""
        return ((self.x1 + self.x2) / 2.0, self.y2)

    @property
    def aspect_ratio(self) -> float:
        """Ratio of width over height."""
        h = self.height
        return (self.width / h) if h > 1e-6 else 0.0

    def iou(self, other: "BBox") -> float:
        """Computes Intersection over Union (IoU) with another bounding box."""
        inter_x1 = max(self.x1, other.x1)
        inter_y1 = max(self.y1, other.y1)
        inter_x2 = min(self.x2, other.x2)
        inter_y2 = min(self.y2, other.y2)

        inter_w = max(0.0, inter_x2 - inter_x1)
        inter_h = max(0.0, inter_y2 - inter_y1)
        inter_area = inter_w * inter_h

        union_area = self.area + other.area - inter_area
        if union_area <= 0.0:
            return 0.0
        return inter_area / union_area

    def to_list(self) -> list[float]:
        return [self.x1, self.y1, self.x2, self.y2]


@dataclass(frozen=True)
class Track:
    """Tracked object instance across time with persistent track_id."""

    track_id: int
    label: Label
    bbox: BBox
    confidence: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "track_id": self.track_id,
            "label": self.label,
            "bbox": [round(c, 1) for c in self.bbox.to_list()],
            "confidence": round(self.confidence, 3),
        }


@dataclass
class Frame:
    """Video frame holding raw pixels (typically numpy ndarray) and UTC capture timestamp."""

    image: Any
    timestamp: datetime
    frame_index: int = 0


@dataclass(frozen=True)
class KeyPoint:
    """Single body joint estimation in image space."""

    x: float
    y: float
    confidence: float


# COCO 17 Keypoints mapping
COCO_KEYPOINTS = {
    0: "nose",
    1: "left_eye",
    2: "right_eye",
    3: "left_ear",
    4: "right_ear",
    5: "left_shoulder",
    6: "right_shoulder",
    7: "left_elbow",
    8: "right_elbow",
    9: "left_wrist",
    10: "right_wrist",
    11: "left_hip",
    12: "right_hip",
    13: "left_knee",
    14: "right_knee",
    15: "left_ankle",
    16: "right_ankle",
}


@dataclass(frozen=True)
class Pose:
    """17 COCO keypoints for a tracked person."""

    keypoints: tuple[KeyPoint, ...]
    track_id: int

    def __post_init__(self) -> None:
        if len(self.keypoints) != 17:
            raise ValueError(
                f"Pose must contain exactly 17 keypoints, got {len(self.keypoints)}"
            )

    def get_keypoint(self, index: int) -> KeyPoint:
        return self.keypoints[index]

    @property
    def nose(self) -> KeyPoint:
        return self.keypoints[0]

    @property
    def left_shoulder(self) -> KeyPoint:
        return self.keypoints[5]

    @property
    def right_shoulder(self) -> KeyPoint:
        return self.keypoints[6]

    @property
    def left_elbow(self) -> KeyPoint:
        return self.keypoints[7]

    @property
    def right_elbow(self) -> KeyPoint:
        return self.keypoints[8]

    @property
    def left_wrist(self) -> KeyPoint:
        return self.keypoints[9]

    @property
    def right_wrist(self) -> KeyPoint:
        return self.keypoints[10]

    @property
    def left_hip(self) -> KeyPoint:
        return self.keypoints[11]

    @property
    def right_hip(self) -> KeyPoint:
        return self.keypoints[12]

    @property
    def left_knee(self) -> KeyPoint:
        return self.keypoints[13]

    @property
    def right_knee(self) -> KeyPoint:
        return self.keypoints[14]

    @property
    def left_ankle(self) -> KeyPoint:
        return self.keypoints[15]

    @property
    def right_ankle(self) -> KeyPoint:
        return self.keypoints[16]

    @property
    def mid_shoulders(self) -> tuple[float, float]:
        return (
            (self.left_shoulder.x + self.right_shoulder.x) / 2.0,
            (self.left_shoulder.y + self.right_shoulder.y) / 2.0,
        )

    @property
    def mid_hips(self) -> tuple[float, float]:
        return (
            (self.left_hip.x + self.right_hip.x) / 2.0,
            (self.left_hip.y + self.right_hip.y) / 2.0,
        )

    @property
    def torso_length(self) -> float:
        """Distance between midpoint of shoulders and midpoint of hips."""
        sx, sy = self.mid_shoulders
        hx, hy = self.mid_hips
        import math

        return math.sqrt((sx - hx) ** 2 + (sy - hy) ** 2)
