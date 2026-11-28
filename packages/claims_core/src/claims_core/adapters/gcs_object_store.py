from typing import Any
from urllib.parse import urlparse

from google.api_core.exceptions import NotFound


class GcsObjectStore:
    """ObjectStore on Google Cloud Storage (gcp runtime), with gs://<bucket>/<key> URIs."""

    def __init__(self, client: Any, bucket: str):
        self._bucket_name = bucket
        self._bucket = client.bucket(bucket)

    @classmethod
    def from_settings(cls, settings: Any) -> "GcsObjectStore":
        from google.cloud import storage

        if not settings.gcs_bucket:
            raise RuntimeError("GCS_BUCKET is not set (needed for RUNTIME=gcp)")
        return cls(storage.Client(project=settings.gcp_project), settings.gcs_bucket)

    def put(self, key: str, data: bytes) -> str:
        self._bucket.blob(key).upload_from_string(data)
        return f"gs://{self._bucket_name}/{key}"

    def get(self, uri: str) -> bytes:
        parsed = urlparse(uri)
        if parsed.scheme != "gs":
            raise ValueError(f"unsupported URI scheme: {uri}")
        if parsed.netloc != self._bucket_name:
            raise ValueError(f"object is in bucket {parsed.netloc}, not {self._bucket_name}")
        try:
            return self._bucket.blob(parsed.path.lstrip("/")).download_as_bytes()
        except NotFound as exc:
            raise FileNotFoundError(uri) from exc
