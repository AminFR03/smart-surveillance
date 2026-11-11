"""Le hub et l'API parlent le même langage : contracts/alert-event.schema.json.

Si le format de l'alerte change sans changer le contrat (ou l'inverse), ces tests
cassent dans la PR, pas le jour de l'intégration.
"""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker

from alerts_api.adapters.inbound.alert_event import AlertEventIn
from alerts_api.config import Settings
from alerts_api.main import create_app
from tests.builders import CONTRACTS, an_event_payload, contract_example

SCHEMA: dict[str, Any] = json.loads(
    (CONTRACTS / "alert-event.schema.json").read_text(encoding="utf-8")
)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
HUB_SAMPLES = sorted((CONTRACTS / "examples").glob("alert-event*.valid.json"))

INVALID_EVENTS = {
    "v1-event": an_event_payload(schema_version=1),
    "not-a-uuid": an_event_payload(event_id="123"),
    "uppercase-site": an_event_payload(site="Parking"),
    "extra-field": an_event_payload(label="person"),
    "missing-zone": {k: v for k, v in an_event_payload().items() if k != "zone"},
    "unknown-event-type": an_event_payload(event_type="theft"),
    "unknown-severity": an_event_payload(severity="high"),
    "score-above-100": an_event_payload(score=101, severity="critical"),
    "severity-too-low-for-score": an_event_payload(score=75, severity="suspect"),
    "severity-too-high-for-score": an_event_payload(score=10, severity="critical"),
    "unknown-reason": an_event_payload(reasons=["suspicious_hat"]),
    "bonus-reasons-alone": an_event_payload(reasons=["night", "multi_camera"]),
    "no-reason": an_event_payload(reasons=[]),
    "duplicate-reason": an_event_payload(reasons=["fight", "fight"]),
    "no-camera": an_event_payload(cameras=[]),
    "duplicate-camera": an_event_payload(cameras=["cam-01", "cam-01"]),
    "negative-track-id": an_event_payload(track_ids=[-1]),
    "duplicate-track-id": an_event_payload(track_ids=[3, 3]),
    "no-keyframe": an_event_payload(keyframes_jpeg_base64=[]),
    "four-keyframes": an_event_payload(keyframes_jpeg_base64=["/9j/"] * 4),
    "clip-flag-as-string": an_event_payload(clip_available="false"),
}


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    app = create_app(Settings(storage_backend="memory", mqtt_enabled=False))
    with TestClient(app) as test_client:
        yield test_client


def test_the_schema_itself_is_valid() -> None:
    Draft202012Validator.check_schema(SCHEMA)


def test_there_is_at_least_one_hub_sample() -> None:
    assert HUB_SAMPLES


@pytest.mark.parametrize("sample", HUB_SAMPLES, ids=lambda path: Path(path).name)
def test_every_hub_sample_matches_the_schema(sample: Path) -> None:
    VALIDATOR.validate(json.loads(sample.read_text(encoding="utf-8")))


@pytest.mark.parametrize("sample", HUB_SAMPLES, ids=lambda path: Path(path).name)
def test_the_api_accepts_every_hub_sample(sample: Path) -> None:
    AlertEventIn.model_validate_json(sample.read_bytes())


def test_the_api_test_builder_produces_contract_compliant_events() -> None:
    VALIDATOR.validate(an_event_payload())


@pytest.mark.parametrize("event", INVALID_EVENTS.values(), ids=INVALID_EVENTS.keys())
def test_schema_and_api_reject_the_same_invalid_events(
    client: TestClient, event: dict[str, Any]
) -> None:
    assert not VALIDATOR.is_valid(event)
    # Par l'API complète : certaines règles (gravité, raisons bonus, doublons) sont dans le domaine.
    assert client.post("/alerts", json=event).status_code == 422


@pytest.mark.parametrize(
    "event",
    [
        an_event_payload(track_ids=[], zone=None),
        an_event_payload(score=60, severity="critical", reasons=["fight"]),
        an_event_payload(score=29, severity="info", reasons=["restricted_zone"]),
        an_event_payload(
            keyframes_jpeg_base64=[an_event_payload()["keyframes_jpeg_base64"][0]] * 3
        ),
    ],
    ids=["no-track-no-zone", "critical-at-60", "info-at-29", "three-keyframes"],
)
def test_schema_and_api_accept_the_same_edge_cases(
    client: TestClient, event: dict[str, Any]
) -> None:
    VALIDATOR.validate(event)
    assert client.post("/alerts", json=event).status_code == 201


def test_the_documented_example_is_stored_end_to_end(client: TestClient) -> None:
    response = client.post("/alerts", json=contract_example())

    assert response.status_code in (200, 201)
    assert client.get(f"/alerts/{contract_example()['event_id']}").status_code == 200


def test_published_openapi_matches_the_code() -> None:
    """contracts/openapi.yaml est généré : `python scripts/export_openapi.py`."""
    published = yaml.safe_load((CONTRACTS / "openapi.yaml").read_text(encoding="utf-8"))

    assert published == create_app(Settings()).openapi(), (
        "contracts/openapi.yaml is out of date: run `python scripts/export_openapi.py` "
        "from cloud-api/ and open a PR approved by P1, P2 and P3"
    )
