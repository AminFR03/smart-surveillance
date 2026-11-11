import io
from datetime import timedelta

from minio import Minio


class MinioPhotoStorage:
    """Photos dans un bucket MinIO / S3.

    `public_client` signe les liens avec l'adresse vue par le navigateur, qui diffère souvent
    de l'adresse interne (ex. `minio:9000` dans Docker contre `localhost:9000` côté poste).
    """

    def __init__(
        self,
        client: Minio,
        bucket: str,
        url_ttl: timedelta,
        public_client: Minio | None = None,
    ) -> None:
        self._client = client
        self._public_client = public_client or client
        self._bucket = bucket
        self._url_ttl = url_ttl

    def ensure_bucket(self) -> None:
        if not self._client.bucket_exists(self._bucket):
            self._client.make_bucket(self._bucket)

    def save(self, key: str, photo: bytes) -> None:
        self._client.put_object(
            self._bucket, key, io.BytesIO(photo), length=len(photo), content_type="image/jpeg"
        )

    def load(self, key: str) -> bytes:
        response = self._client.get_object(self._bucket, key)
        try:
            data: bytes = response.read()
            return data
        finally:
            response.close()
            response.release_conn()

    def temporary_url(self, key: str) -> str | None:
        url: str = self._public_client.presigned_get_object(
            self._bucket, key, expires=self._url_ttl
        )
        return url

    def ping(self) -> None:
        self._client.bucket_exists(self._bucket)
