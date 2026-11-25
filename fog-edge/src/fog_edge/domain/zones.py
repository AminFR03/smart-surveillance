"""Zone definitions and geometric polygon containment algorithms (pure Python)."""

from dataclasses import dataclass
from typing import Any, Literal, Sequence

from fog_edge.domain.detection import BBox, Track

ZoneKind = Literal["parking_spots", "restricted", "entrance", "general"]


@dataclass(frozen=True)
class Zone:
    """Configured spatial zone defined by a polygon in pixel space."""

    name: str
    kind: ZoneKind
    polygon: tuple[tuple[float, float], ...]  # List of (x, y) vertices

    def __post_init__(self) -> None:
        if len(self.polygon) < 3:
            raise ValueError(
                f"Zone {self.name} polygon must contain at least 3 vertices"
            )


def point_in_polygon(
    point: tuple[float, float], polygon: Sequence[tuple[float, float]]
) -> bool:
    """Ray casting algorithm to determine if a 2D point is inside an arbitrary polygon.

    Handles convex, concave and self-intersecting boundaries.
    """
    x, y = point
    n = len(polygon)
    inside = False

    p1x, p1y = polygon[0]
    for i in range(1, n + 1):
        p2x, p2y = polygon[i % n]
        # Check if point is on horizontal ray
        if min(p1y, p2y) < y <= max(p1y, p2y):
            if x <= max(p1x, p2x):
                # Calculate x-intersection of edge with ray y
                if p1y != p2y:
                    xinters = (y - p1y) * (p2x - p1x) / (p2y - p1y) + p1x
                else:
                    xinters = p1x
                if p1x == p2x or x <= xinters:
                    inside = not inside
        p1x, p1y = p2x, p2y

    return inside


def bbox_overlaps_zone(bbox: BBox, zone: Zone) -> bool:
    """Evaluates if a track's bounding box is inside a zone.

    Per specification (section 8.2):
    A track is considered 'in zone' if the bottom-center of the bbox (the person's feet
    or vehicle ground contact point) falls within the zone polygon.
    """
    feet_point = bbox.bottom_center
    return point_in_polygon(feet_point, zone.polygon)


def rescale_polygon(
    polygon: Sequence[tuple[float, float]], orig_w: int, orig_h: int, target_size: int
) -> tuple[tuple[float, float], ...]:
    """Rescales polygon coordinates when image input size differs from reference resolution."""
    scale_x = target_size / orig_w
    scale_y = target_size / orig_h
    return tuple((p[0] * scale_x, p[1] * scale_y) for p in polygon)


def parse_zones_dict(data: dict[str, Any], input_size: int = 0) -> list[Zone]:
    """Parses dictionary loaded from YAML into Zone domain objects, with optional rescaling."""
    orig_w = data.get("image_width", 1920)
    orig_h = data.get("image_height", 1080)
    zones = []

    for item in data.get("zones", []):
        name = item["name"]
        kind = item["kind"]
        raw_poly = [(float(pt[0]), float(pt[1])) for pt in item["polygon"]]

        if input_size > 0 and (orig_w != input_size or orig_h != input_size):
            poly = rescale_polygon(raw_poly, orig_w, orig_h, input_size)
        else:
            poly = tuple(raw_poly)

        zones.append(Zone(name=name, kind=kind, polygon=poly))

    return zones


@dataclass
class ZoneChecker:
    """Evaluator checking tracks against active camera zones."""

    zones: list[Zone]

    def get_zones_for_track(self, track: Track) -> list[Zone]:
        """Returns all zones containing the track's bottom center."""
        return [z for z in self.zones if bbox_overlaps_zone(track.bbox, z)]

    def is_in_restricted_zone(self, track: Track) -> bool:
        """Convenience check: is track inside any zone marked as 'restricted'."""
        for z in self.zones:
            if z.kind == "restricted" and bbox_overlaps_zone(track.bbox, z):
                return True
        return False
