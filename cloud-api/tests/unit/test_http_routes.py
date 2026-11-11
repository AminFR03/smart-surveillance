from datetime import timedelta
from uuid import uuid4

from fastapi.testclient import TestClient

from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.container import Services
from tests.builders import DETECTED_AT, JPEG, FixedClock, an_alert, an_event_payload


class TestHealth:
    def test_health_is_ok(self, client: TestClient) -> None:
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_ready_is_ok_when_dependencies_answer(self, client: TestClient) -> None:
        assert client.get("/health/ready").status_code == 200

    def test_ready_is_503_when_a_dependency_fails(
        self, repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage
    ) -> None:
        def broken() -> None:
            raise ConnectionError("postgres down")

        from alerts_api.config import Settings
        from alerts_api.main import create_app

        services = Services.build(repository, photos, FixedClock(), check_ready=broken)
        with TestClient(create_app(Settings(), services=services)) as client:
            response = client.get("/health/ready")

        assert response.status_code == 503
        assert response.json() == {"detail": "dependency unavailable"}


class TestPostAlert:
    def test_stores_a_valid_event(self, client: TestClient) -> None:
        payload = an_event_payload()

        response = client.post("/alerts", json=payload)

        assert response.status_code == 201
        assert response.json() == {"event_id": payload["event_id"], "status": "stored"}
        assert client.get(f"/alerts/{payload['event_id']}").status_code == 200

    def test_returns_200_for_an_already_received_event(self, client: TestClient) -> None:
        payload = an_event_payload()
        client.post("/alerts", json=payload)

        response = client.post("/alerts", json=payload)

        assert response.status_code == 200
        assert response.json()["status"] == "duplicate"

    def test_rejects_an_event_that_breaks_the_contract(self, client: TestClient) -> None:
        response = client.post("/alerts", json=an_event_payload(event_type="theft"))

        assert response.status_code == 422

    def test_rejects_a_v1_event(self, client: TestClient) -> None:
        response = client.post("/alerts", json=an_event_payload(schema_version=1))

        assert response.status_code == 422

    def test_rejects_unknown_fields(self, client: TestClient) -> None:
        response = client.post("/alerts", json=an_event_payload(label="person"))

        assert response.status_code == 422

    def test_rejects_invalid_base64(self, client: TestClient) -> None:
        response = client.post("/alerts", json=an_event_payload(keyframes_jpeg_base64=["@@@@"]))

        assert response.status_code == 422

    def test_rejects_a_keyframe_that_is_not_a_jpeg_and_counts_it(self, client: TestClient) -> None:
        response = client.post(
            "/alerts", json=an_event_payload(keyframes_jpeg_base64=["iVBORw0KGgo="])
        )

        assert response.status_code == 422
        assert "JPEG" in response.json()["detail"]
        assert 'alerts_rejected_total{source="http"} 1.0' in client.get("/metrics").text

    def test_rejects_a_severity_that_does_not_match_the_score(self, client: TestClient) -> None:
        response = client.post("/alerts", json=an_event_payload(score=80, severity="suspect"))

        assert response.status_code == 422
        assert "severity" in response.json()["detail"]

    def test_normalises_a_non_utc_detection_time(self, client: TestClient) -> None:
        payload = an_event_payload(detected_at="2026-11-20T23:14:03+01:00")
        client.post("/alerts", json=payload)

        body = client.get(f"/alerts/{payload['event_id']}").json()

        assert body["detected_at"] == "2026-11-20T22:14:03Z"


class TestListAlerts:
    def test_lists_alerts_newest_first_with_pagination_info(
        self, client: TestClient, repository: InMemoryAlertRepository
    ) -> None:
        older = an_alert(detected_at=DETECTED_AT - timedelta(minutes=1))
        newer = an_alert()
        repository.add(older)
        repository.add(newer)

        body = client.get("/alerts", params={"limit": 10}).json()

        assert [item["event_id"] for item in body["items"]] == [
            str(newer.event_id),
            str(older.event_id),
        ]
        assert body["total"] == 2
        assert body["limit"] == 10
        assert body["offset"] == 0

    def test_exposes_the_expected_fields(
        self, client: TestClient, repository: InMemoryAlertRepository
    ) -> None:
        alert = an_alert()
        repository.add(alert)

        item = client.get("/alerts").json()["items"][0]

        assert item == {
            "event_id": str(alert.event_id),
            "site": "parking-nord",
            "hub_node": "hub-1",
            "event_type": "loitering",
            "severity": "suspect",
            "score": 35,
            "reasons": ["loitering_near_car", "night"],
            "cameras": ["cam-01", "cam-02"],
            "track_ids": [12],
            "zone": "zone-b",
            "detected_at": "2026-11-20T22:14:03Z",
            "received_at": "2026-11-20T22:14:04Z",
            "keyframe_urls": [f"/alerts/{alert.event_id}/keyframes/0"],
            "clip_available": False,
        }

    def test_filters_with_query_parameters(
        self, client: TestClient, repository: InMemoryAlertRepository
    ) -> None:
        wanted = an_alert(
            event_type="violence",
            severity="critical",
            score=65,
            reasons=("fight", "night"),
            cameras=("cam-03",),
            zone="zone-a",
        )
        repository.add(wanted)
        repository.add(an_alert())

        body = client.get(
            "/alerts",
            params={
                "site": "parking-nord",
                "camera_id": "cam-03",
                "event_type": "violence",
                "severity": "critical",
                "zone": "zone-a",
                "min_score": 60,
                "from": "2026-11-20T22:00:00Z",
                "to": "2026-11-20T23:00:00Z",
            },
        ).json()

        assert [item["event_id"] for item in body["items"]] == [str(wanted.event_id)]

    def test_treats_dates_without_timezone_as_utc(
        self, client: TestClient, repository: InMemoryAlertRepository
    ) -> None:
        repository.add(an_alert())

        body = client.get("/alerts", params={"from": "2026-11-20T22:14:03"}).json()

        assert body["total"] == 1

    def test_rejects_unknown_type_and_severity_filters(self, client: TestClient) -> None:
        assert client.get("/alerts", params={"event_type": "theft"}).status_code == 422
        assert client.get("/alerts", params={"severity": "high"}).status_code == 422

    def test_rejects_a_minimum_score_over_100(self, client: TestClient) -> None:
        assert client.get("/alerts", params={"min_score": 101}).status_code == 422

    def test_rejects_an_inverted_date_interval(self, client: TestClient) -> None:
        response = client.get(
            "/alerts", params={"from": "2026-11-02T00:00:00Z", "to": "2026-11-01T00:00:00Z"}
        )

        assert response.status_code == 422

    def test_rejects_a_page_size_over_the_limit(self, client: TestClient) -> None:
        assert client.get("/alerts", params={"limit": 201}).status_code == 422


class TestGetAlert:
    def test_returns_404_for_an_unknown_alert(self, client: TestClient) -> None:
        response = client.get(f"/alerts/{uuid4()}")

        assert response.status_code == 404

    def test_returns_422_for_a_malformed_id(self, client: TestClient) -> None:
        assert client.get("/alerts/not-a-uuid").status_code == 422


class TestGetKeyframe:
    def test_streams_the_jpeg_when_storage_has_no_links(
        self,
        client: TestClient,
        repository: InMemoryAlertRepository,
        photos: InMemoryPhotoStorage,
    ) -> None:
        alert = an_alert()
        repository.add(alert)
        photos.save(alert.keyframe_keys[0], JPEG)

        response = client.get(f"/alerts/{alert.event_id}/keyframes/0")

        assert response.status_code == 200
        assert response.headers["content-type"] == "image/jpeg"
        assert response.content == JPEG

    def test_redirects_to_a_temporary_link(self, repository: InMemoryAlertRepository) -> None:
        class LinkingStorage(InMemoryPhotoStorage):
            def temporary_url(self, key: str) -> str | None:
                return f"http://minio.local/{key}?X-Amz-Signature=abc"

        from alerts_api.config import Settings
        from alerts_api.main import create_app

        alert = an_alert()
        repository.add(alert)
        services = Services.build(repository, LinkingStorage(), FixedClock())
        with TestClient(create_app(Settings(), services=services)) as client:
            response = client.get(f"/alerts/{alert.event_id}/keyframes/0", follow_redirects=False)

        assert response.status_code == 307
        assert response.headers["location"].startswith(
            f"http://minio.local/{alert.keyframe_keys[0]}"
        )

    def test_returns_404_for_an_unknown_alert(self, client: TestClient) -> None:
        assert client.get(f"/alerts/{uuid4()}/keyframes/0").status_code == 404

    def test_returns_404_for_a_missing_keyframe(
        self, client: TestClient, repository: InMemoryAlertRepository
    ) -> None:
        alert = an_alert()
        repository.add(alert)

        assert client.get(f"/alerts/{alert.event_id}/keyframes/2").status_code == 404

    def test_returns_422_for_an_index_out_of_the_contract(self, client: TestClient) -> None:
        assert client.get(f"/alerts/{uuid4()}/keyframes/3").status_code == 422


class TestMetrics:
    def test_counts_received_and_duplicate_alerts(self, client: TestClient) -> None:
        payload = an_event_payload()
        client.post("/alerts", json=payload)
        client.post("/alerts", json=payload)

        text = client.get("/metrics").text

        assert 'alerts_received_total{source="http"} 1.0' in text
        assert 'alerts_duplicate_total{source="http"} 1.0' in text
        assert 'ingest_seconds_count{source="http"} 2.0' in text
