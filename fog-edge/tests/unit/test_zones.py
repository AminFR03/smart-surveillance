"""Unit tests for zones and geometric inclusion algorithms."""

from fog_edge.domain.detection import BBox, Track
from fog_edge.domain.zones import (
    Zone,
    ZoneChecker,
    bbox_overlaps_zone,
    parse_zones_dict,
    point_in_polygon,
)


def test_point_in_convex_polygon():
    # Square [0, 0] to [100, 100]
    poly = ((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0))

    assert point_in_polygon((50.0, 50.0), poly) is True
    assert point_in_polygon((150.0, 50.0), poly) is False
    assert point_in_polygon((-10.0, 50.0), poly) is False
    assert point_in_polygon((50.0, 110.0), poly) is False


def test_point_in_concave_polygon():
    # L-shaped polygon
    l_poly = (
        (0.0, 0.0),
        (100.0, 0.0),
        (100.0, 50.0),
        (50.0, 50.0),
        (50.0, 100.0),
        (0.0, 100.0),
    )

    # Point in bottom-left branch of L
    assert point_in_polygon((25.0, 75.0), l_poly) is True
    # Point in top branch of L
    assert point_in_polygon((75.0, 25.0), l_poly) is True
    # Point in the cut-out corner (indent of L)
    assert point_in_polygon((75.0, 75.0), l_poly) is False


def test_bbox_overlaps_zone_uses_bottom_center():
    # Zone covers [100, 400] to [300, 600]
    zone = Zone(
        name="test_zone",
        kind="parking_spots",
        polygon=((100.0, 400.0), (300.0, 400.0), (300.0, 600.0), (100.0, 600.0)),
    )

    # Box 1: feet (bottom-center) inside zone
    # Center: (200, 300) which is OUTSIDE zone y < 400, but bottom_center: (200, 450) is INSIDE zone!
    box_feet_inside = BBox(x1=150.0, y1=150.0, x2=250.0, y2=450.0)
    assert bbox_overlaps_zone(box_feet_inside, zone) is True

    # Box 2: top is inside zone, but feet (bottom_center) is OUTSIDE (y=650 > 600)
    box_feet_outside = BBox(x1=150.0, y1=500.0, x2=250.0, y2=650.0)
    assert bbox_overlaps_zone(box_feet_outside, zone) is False


def test_zone_checker_restricted_zone():
    zone_normal = Zone(
        name="parking",
        kind="parking_spots",
        polygon=((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)),
    )
    zone_restricted = Zone(
        name="secure_vault",
        kind="restricted",
        polygon=((200.0, 200.0), (300.0, 200.0), (300.0, 300.0), (200.0, 300.0)),
    )
    checker = ZoneChecker(zones=[zone_normal, zone_restricted])

    track_normal = Track(
        track_id=1,
        label="person",
        bbox=BBox(x1=20, y1=20, x2=80, y2=80),
        confidence=0.9,
    )
    assert checker.is_in_restricted_zone(track_normal) is False
    assert len(checker.get_zones_for_track(track_normal)) == 1

    track_intruder = Track(
        track_id=2,
        label="person",
        bbox=BBox(x1=220, y1=220, x2=280, y2=280),
        confidence=0.9,
    )
    assert checker.is_in_restricted_zone(track_intruder) is True


def test_parse_zones_yaml_data():
    raw_data = {
        "camera_id": "cam-01",
        "image_width": 1920,
        "image_height": 1080,
        "zones": [
            {
                "name": "zone-entrance",
                "kind": "entrance",
                "polygon": [[100, 100], [500, 100], [500, 500], [100, 500]],
            }
        ],
    }
    zones = parse_zones_dict(raw_data)
    assert len(zones) == 1
    assert zones[0].name == "zone-entrance"
    assert zones[0].kind == "entrance"
    assert len(zones[0].polygon) == 4
