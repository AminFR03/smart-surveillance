"""Alertes v2 de démonstration pour le tableau de bord (présentation, tests manuels).

    python scripts/demo_alerts.py --seed              # 8 alertes variées d'un coup
    python scripts/demo_alerts.py --live 15           # puis une nouvelle alerte toutes les 15 s

Les images clés sont tirées des vidéos de eval/videos/ (bagarres airtlab, esplanade EPFL)
quand OpenCV est installé ; sinon une petite image JPEG neutre est utilisée.
Les alertes passent par POST /alerts : même contrat que le fog-hub (schema_version 2).
"""

import argparse
import base64
import json
import time
import urllib.error
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = REPO / "contracts" / "examples" / "alert-event.valid.json"
MAX_JPEG_BYTES = 140 * 1024

# (type, gravité, score, raisons, caméras, zone, pistes, images [(vidéo, seconde)], décalage)
SCENARIOS: list[dict[str, Any]] = [
    {
        "event_type": "violence",
        "severity": "critical",
        "score": 65,
        "reasons": ["fight", "multi_camera"],
        "cameras": ["cam-01", "cam-02"],
        "zone": "zone-a",
        "track_ids": [3, 4],
        "frames": [
            ("airtlab/cam01.mp4", 7.0),
            ("airtlab/cam02.mp4", 7.0),
            ("airtlab/cam01.mp4", 8.0),
        ],
    },
    {
        "event_type": "loitering",
        "severity": "suspect",
        "score": 35,
        "reasons": ["loitering_near_car", "night"],
        "cameras": ["cam-03"],
        "zone": "zone-b",
        "track_ids": [12],
        "frames": [("cam03.mp4", 10.0), ("cam03.mp4", 14.0)],
    },
    {
        "event_type": "intrusion",
        "severity": "suspect",
        "score": 30,
        "reasons": ["restricted_zone"],
        "cameras": ["cam-02"],
        "zone": "zone-c",
        "track_ids": [7],
        "frames": [("cam02.mp4", 35.0)],
    },
    {
        "event_type": "violence",
        "severity": "critical",
        "score": 80,
        "reasons": ["fight", "person_down"],
        "cameras": ["cam-02"],
        "zone": "zone-a",
        "track_ids": [5, 9],
        "frames": [("airtlab/cam02.mp4", 22.0), ("airtlab/cam02.mp4", 24.0)],
    },
    {
        "event_type": "loitering",
        "severity": "info",
        "score": 20,
        "reasons": ["loitering_near_car"],
        "cameras": ["cam-01"],
        "zone": "zone-b",
        "track_ids": [2],
        "frames": [("cam01.mp4", 12.0)],
    },
    {
        # Rejouée après une coupure réseau : détectée 6 min avant d'arriver au cloud.
        "event_type": "loitering",
        "severity": "suspect",
        "score": 45,
        "reasons": ["vehicle_tour", "loitering_near_car"],
        "cameras": ["cam-01", "cam-03"],
        "zone": "zone-b",
        "track_ids": [8],
        "replay_minutes": 6,
        "frames": [("cam01.mp4", 40.0), ("cam03.mp4", 40.0)],
    },
    {
        "event_type": "intrusion",
        "severity": "critical",
        "score": 60,
        "reasons": ["restricted_zone", "night", "multi_camera"],
        "cameras": ["cam-01", "cam-02", "cam-03"],
        "zone": "zone-c",
        "track_ids": [14, 15],
        "frames": [("cam01.mp4", 35.0), ("cam02.mp4", 35.0), ("cam03.mp4", 35.0)],
    },
    {
        "event_type": "violence",
        "severity": "critical",
        "score": 70,
        "reasons": ["fight", "night"],
        "cameras": ["cam-01"],
        "zone": "zone-a",
        "track_ids": [21, 22],
        "frames": [("airtlab/cam01.mp4", 41.0), ("airtlab/cam01.mp4", 42.0)],
    },
]


def fallback_jpeg() -> str:
    example = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    return str(example["keyframes_jpeg_base64"][0])


def keyframe(videos: Path, video: str, second: float) -> str | None:
    """Une image de la vidéo, réduite à 640 px et < 140 Ko, en base64 ; None si impossible."""
    try:
        import cv2
    except ImportError:
        return None
    capture = cv2.VideoCapture(str(videos / video))
    if not capture.isOpened():
        return None
    capture.set(cv2.CAP_PROP_POS_MSEC, second * 1000)
    ok, image = capture.read()
    capture.release()
    if not ok:
        return None
    height, width = image.shape[:2]
    if width > 640:
        image = cv2.resize(image, (640, int(height * 640 / width)))
    for quality in (85, 70, 55, 40):
        ok, encoded = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
        if ok and len(encoded) <= MAX_JPEG_BYTES:
            return base64.b64encode(encoded.tobytes()).decode("ascii")
    return None


def build_event(
    scenario: dict[str, Any], videos: Path, detected_at: datetime, site: str
) -> dict[str, Any]:
    frames = [keyframe(videos, video, second) for video, second in scenario["frames"]]
    keyframes = [frame for frame in frames if frame] or [fallback_jpeg()]
    return {
        "schema_version": 2,
        "event_id": str(uuid.uuid4()),
        "site": site,
        "hub_node": "hub-1",
        "event_type": scenario["event_type"],
        "severity": scenario["severity"],
        "score": scenario["score"],
        "reasons": scenario["reasons"],
        "cameras": scenario["cameras"],
        "track_ids": scenario["track_ids"],
        "zone": scenario["zone"],
        "detected_at": detected_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "keyframes_jpeg_base64": keyframes[:3],
        "clip_available": False,
    }


def post(api: str, event: dict[str, Any]) -> str:
    request = urllib.request.Request(
        f"{api.rstrip('/')}/alerts",
        data=json.dumps(event).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return str(json.loads(response.read())["status"])
    except urllib.error.HTTPError as error:
        raise SystemExit(
            f"L'API a refusé l'alerte ({error.code}) : {error.read().decode()}"
        ) from error
    except urllib.error.URLError as error:
        raise SystemExit(f"API injoignable sur {api} : {error.reason}") from error


def describe(event: dict[str, Any], status: str) -> str:
    return (
        f"{status:9s} {event['severity']:8s} {event['event_type']:13s} score {event['score']:3d} "
        f"{','.join(event['cameras']):22s} {len(event['keyframes_jpeg_base64'])} image(s)"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api", default="http://localhost:8000", help="adresse de l'API d'alertes")
    parser.add_argument("--videos-dir", type=Path, default=REPO / "eval" / "videos")
    parser.add_argument("--site", default="parking-nord")
    parser.add_argument("--seed", action="store_true", help="envoyer les 8 scénarios d'un coup")
    parser.add_argument("--live", type=float, metavar="SECONDES", help="une alerte toutes les N s")
    args = parser.parse_args()
    if not args.seed and not args.live:
        parser.error("choisir --seed, --live N, ou les deux")

    if args.seed:
        now = datetime.now(UTC)
        for index, scenario in enumerate(SCENARIOS):
            # Quelques secondes d'écart pour l'ordre ; seule l'alerte « rejouée » a un grand délai.
            detected = now - timedelta(seconds=2 * (len(SCENARIOS) - index))
            detected -= timedelta(minutes=scenario.get("replay_minutes", 0))
            event = build_event(scenario, args.videos_dir, detected, args.site)
            print(describe(event, post(args.api, event)))

    if args.live:
        print(f"Une nouvelle alerte toutes les {args.live:g} s (Ctrl+C pour arrêter)")
        index = 0
        try:
            while True:
                time.sleep(args.live)
                scenario = SCENARIOS[index % len(SCENARIOS)]
                event = build_event(scenario, args.videos_dir, datetime.now(UTC), args.site)
                print(describe(event, post(args.api, event)))
                index += 1
        except KeyboardInterrupt:
            print("Arrêt.")


if __name__ == "__main__":
    main()
