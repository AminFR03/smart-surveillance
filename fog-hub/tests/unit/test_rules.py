"""Règles du hub : zone interdite, rôdeur, tour de véhicules, violence (logique pure)."""

from datetime import datetime, timedelta, timezone

import pytest

from fog_hub.domain.rules.intrusion import IntrusionRule
from fog_hub.domain.rules.loitering import LoiteringRule
from fog_hub.domain.rules.violence import FIGHT_WRIST_SPEED, ViolenceRule
from fog_hub.domain.track_state import TrackSnapshot
from fog_hub.domain.zones import (
    Zone,
    load_zones_dir,
    point_in_polygon,
    restricted_zone_at,
)

T0 = datetime(2026, 11, 20, 22, 0, 0, tzinfo=timezone.utc)
ZONE = Zone("zone-c", "restricted", ((0, 200), (100, 200), (100, 300), (0, 300)))


def person(
    track_id: int, bbox: list[float], t: float, camera: str = "cam-01"
) -> TrackSnapshot:
    return TrackSnapshot(
        track_id, "person", bbox, 0.9, camera, T0 + timedelta(seconds=t)
    )


def car(track_id: int, bbox: list[float], t: float) -> TrackSnapshot:
    return TrackSnapshot(
        track_id, "car", bbox, 0.9, "cam-01", T0 + timedelta(seconds=t)
    )


class TestZones:
    def test_point_in_polygon(self) -> None:
        assert point_in_polygon((50, 250), ZONE.polygon)
        assert not point_in_polygon((150, 250), ZONE.polygon)

    def test_only_restricted_zones_count(self) -> None:
        parking = Zone("p", "parking_spots", ZONE.polygon)
        assert restricted_zone_at((50, 250), [parking]) is None
        assert restricted_zone_at((50, 250), [parking, ZONE]) == "zone-c"

    def test_loads_one_file_per_camera(self, tmp_path) -> None:  # type: ignore[no-untyped-def]
        (tmp_path / "cam-01.zones.yaml").write_text(
            "camera_id: cam-01\nimage_width: 360\nimage_height: 288\nzones:\n"
            "  - name: z\n    kind: restricted\n    polygon: [[0, 0], [10, 0], [10, 10]]\n",
            encoding="utf-8",
        )

        zones = load_zones_dir(tmp_path, ["cam-01", "cam-02"])

        assert list(zones) == ["cam-01"]
        assert zones["cam-01"][0].polygon == ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0))


class TestIntrusion:
    def test_needs_the_feet_in_the_zone_for_two_seconds(self) -> None:
        rule = IntrusionRule()
        inside = [40, 100, 60, 250]  # pieds en (50, 250)

        assert rule.evaluate(person(1, inside, 0.0), [ZONE]) is None
        assert rule.evaluate(person(1, inside, 1.0), [ZONE]) is None
        assert rule.evaluate(person(1, inside, 2.0), [ZONE]) == "zone-c"

    def test_leaving_the_zone_resets_the_timer(self) -> None:
        rule = IntrusionRule()
        rule.evaluate(person(1, [40, 100, 60, 250], 0.0), [ZONE])
        rule.evaluate(person(1, [140, 100, 160, 250], 1.5), [ZONE])  # sorti

        assert rule.evaluate(person(1, [40, 100, 60, 250], 3.0), [ZONE]) is None

    def test_a_head_in_the_zone_is_not_enough(self) -> None:
        rule = IntrusionRule()
        tall = [
            40,
            210,
            60,
            199,
        ]  # boîte qui touche la zone, mais les pieds sont dehors
        rule.evaluate(person(1, tall, 0), [ZONE])

        assert rule.evaluate(person(1, tall, 5), [ZONE]) is None


class TestLoitering:
    def test_staying_near_a_car_for_20_seconds(self) -> None:
        rule = LoiteringRule()
        the_car = car(7, [100, 100, 300, 200], 0)
        near = [290, 120, 330, 230]

        assert rule.evaluate(person(1, near, 0), [the_car]) == ([], [])
        assert rule.evaluate(person(1, near, 19), [the_car])[0] == []
        reasons, cars = rule.evaluate(person(1, near, 20), [the_car])

        assert reasons == ["loitering_near_car"]
        assert cars == [7]

    def test_walking_past_a_car_is_not_loitering(self) -> None:
        rule = LoiteringRule()
        the_car = car(7, [100, 100, 300, 200], 0)
        rule.evaluate(person(1, [290, 120, 330, 230], 0), [the_car])
        rule.evaluate(person(1, [600, 120, 640, 230], 5), [the_car])  # parti

        assert rule.evaluate(person(1, [290, 120, 330, 230], 25), [the_car])[0] == []

    def test_going_round_three_cars_is_a_vehicle_tour(self) -> None:
        rule = LoiteringRule()
        cars = [car(i, [i * 400, 100, i * 400 + 200, 200], 0) for i in range(3)]
        for i, c in enumerate(cars):
            reasons, _ = rule.evaluate(
                person(1, [c.bbox[2] - 5, 120, c.bbox[2] + 30, 230], i * 30), [c]
            )

        assert "vehicle_tour" in reasons


class TestViolence:
    @pytest.mark.parametrize(
        "speed", [9.02, 7.62, 5.74, 4.10]
    )  # bagarres mesurées (airtlab)
    def test_fast_arms_above_the_threshold_is_a_fight(self, speed: float) -> None:
        candidate = {"type": "fast_arms", "features": {"wrist_speed_max": speed}}

        assert ViolenceRule().evaluate(candidate) == ["fight"]

    @pytest.mark.parametrize(
        "speed", [3.41, 3.21, 2.47, 2.0]
    )  # gens qui discutent (mesuré)
    def test_people_talking_with_their_hands_is_not_a_fight(self, speed: float) -> None:
        candidate = {"type": "fast_arms", "features": {"wrist_speed_max": speed}}

        assert ViolenceRule().evaluate(candidate) == []

    def test_the_threshold_matches_our_measures(self) -> None:
        assert 3.41 < FIGHT_WRIST_SPEED <= 4.10

    def test_close_contact_alone_is_nothing(self) -> None:
        assert ViolenceRule().evaluate({"type": "close_contact", "features": {}}) == []

    def test_person_down(self) -> None:
        candidate = {"type": "person_down", "features": {"is_person_down": True}}

        assert ViolenceRule().evaluate(candidate) == ["person_down"]
