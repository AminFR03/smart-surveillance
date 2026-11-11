"""L'API et le fog parlent le même langage : contracts/alert-event.schema.json.

Si P2 change le format de l'événement sans changer le contrat (ou l'inverse), ces tests
cassent dans la PR, pas le jour de l'intégration.
"""

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import ValidationError

from alerts_api.adapters.inbound.alert_event import AlertEventIn
from alerts_api.config import Settings
from alerts_api.main import create_app
from tests.builders import CONTRACTS, an_event_payload, contract_example

SCHEMA: dict[str, Any] = json.loads(
    (CONTRACTS / "alert-event.schema.json").read_text(encoding="utf-8")
)
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())
FOG_SAMPLES = sorted((CONTRACTS / "examples").glob("*.valid.json"))

INVALID_EVENTS = {
    "unknown-label": an_event_payload(label="dog"),
    "confidence-above-one": an_event_payload(confidence=1.2),
    "three-coordinates": an_event_payload(bbox=[1, 2, 3]),
    "negative-coordinate": an_event_payload(bbox=[-1, 2, 3, 4]),
    "wrong-schema-version": an_event_payload(schema_version=2),
    "not-a-uuid": an_event_payload(event_id="123"),
    "uppercase-site": an_event_payload(site="Parking"),
    "extra-field": an_event_payload(extra=True),
}


def test_the_schema_itself_is_valid() -> None:
    Draft202012Validator.check_schema(SCHEMA)


@pytest.mark.parametrize("sample", FOG_SAMPLES, ids=lambda path: Path(path).name)
def test_every_fog_sample_matches_the_schema(sample: Path) -> None:
    VALIDATOR.validate(json.loads(sample.read_text(encoding="utf-8")))


@pytest.mark.parametrize("sample", FOG_SAMPLES, ids=lambda path: Path(path).name)
def test_the_api_accepts_every_fog_sample(sample: Path) -> None:
    AlertEventIn.model_validate_json(sample.read_bytes())


def test_the_api_test_builder_produces_contract_compliant_events() -> None:
    VALIDATOR.validate(an_event_payload())


@pytest.mark.parametrize("event", INVALID_EVENTS.values(), ids=INVALID_EVENTS.keys())
def test_schema_and_api_reject_the_same_invalid_events(event: dict[str, Any]) -> None:
    assert not VALIDATOR.is_valid(event)
    with pytest.raises(ValidationError):
        AlertEventIn.model_validate(event)


def test_the_documented_example_is_stored_end_to_end() -> None:
    app = create_app(Settings(storage_backend="memory", mqtt_enabled=False))
    with TestClient(app) as client:
        response = client.post("/alerts", json=contract_example())

    assert response.status_code == 201


def test_published_openapi_matches_the_code() -> None:
    """contracts/openapi.yaml est généré : `python scripts/export_openapi.py`."""
    published = yaml.safe_load((CONTRACTS / "openapi.yaml").read_text(encoding="utf-8"))

    assert published == create_app(Settings()).openapi(), (
        "contracts/openapi.yaml is out of date: run `python scripts/export_openapi.py` "
        "from cloud-api/ and open a PR approved by P1, P2 and P3"
    )
