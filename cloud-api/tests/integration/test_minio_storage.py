from collections.abc import Iterator
from datetime import timedelta

import httpx
import pytest

from alerts_api.adapters.outbound.minio_storage import MinioPhotoStorage
from tests.builders import JPEG

# MinIO ne publie plus d'images gratuites sur Docker Hub ni Quay ; Chainguard en maintient une.
MINIO_IMAGE = "cgr.dev/chainguard/minio:latest"


@pytest.fixture(scope="module")
def storage() -> Iterator[MinioPhotoStorage]:
    from testcontainers.minio import MinioContainer

    with MinioContainer(MINIO_IMAGE) as minio:
        photos = MinioPhotoStorage(
            client=minio.get_client(), bucket="alert-photos", url_ttl=timedelta(minutes=5)
        )
        photos.ensure_bucket()
        yield photos


def test_saves_and_loads_a_photo(storage: MinioPhotoStorage) -> None:
    storage.save("parking-nord/cam-01/a.jpg", JPEG)

    assert storage.load("parking-nord/cam-01/a.jpg") == JPEG


def test_temporary_url_serves_the_photo(storage: MinioPhotoStorage) -> None:
    storage.save("parking-nord/cam-01/b.jpg", JPEG)

    url = storage.temporary_url("parking-nord/cam-01/b.jpg")

    assert url is not None
    response = httpx.get(url)
    assert response.status_code == 200
    assert response.content == JPEG


def test_ensure_bucket_is_idempotent(storage: MinioPhotoStorage) -> None:
    storage.ensure_bucket()
    storage.ping()
