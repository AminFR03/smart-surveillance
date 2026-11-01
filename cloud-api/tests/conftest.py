from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.config import Settings
from alerts_api.container import Services
from alerts_api.main import create_app
from tests.builders import FixedClock


@pytest.fixture
def repository() -> InMemoryAlertRepository:
    return InMemoryAlertRepository()


@pytest.fixture
def photos() -> InMemoryPhotoStorage:
    return InMemoryPhotoStorage()


@pytest.fixture
def services(repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage) -> Services:
    return Services.build(repository, photos, FixedClock())


@pytest.fixture
def client(services: Services) -> Iterator[TestClient]:
    app = create_app(Settings(storage_backend="memory", mqtt_enabled=False), services=services)
    with TestClient(app) as test_client:
        yield test_client
