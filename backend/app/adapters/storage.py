"""File storage behind an interface.

Dev keeps files in a local folder. Production uses an S3-compatible bucket (H6.2), such as
Cloudflare R2 or AWS S3, chosen by settings. Both adapters use the same key rules.
"""

from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

from app.config import Settings, cached_settings


class FileStorage(Protocol):
    """Anything that can save and read private files by key."""

    def save(self, key: str, data: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...


def check_key(key: str) -> str:
    """Keys are relative paths made by the app. Refuse anything that could leave the storage folder or bucket path."""
    parts = key.split("/")
    if key.startswith("/") or "\\" in key or any(part in ("..", "") for part in parts):
        raise ValueError(f"Invalid storage key: {key!r}")
    return key


class LocalFileStorage:
    """Stores files in a folder on this machine."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def save(self, key: str, data: bytes) -> None:
        path = self.root / check_key(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes:
        return (self.root / check_key(key)).read_bytes()

    def delete(self, key: str) -> None:
        """Remove a file. A file that is already gone is not an error."""
        (self.root / check_key(key)).unlink(missing_ok=True)


_MISSING_CODES = {"NoSuchKey", "404", "NotFound"}


class S3FileStorage:
    """Stores files in an S3-compatible bucket. Objects are private: no public ACL is ever set."""

    def __init__(self, bucket: str, client: Any) -> None:
        self.bucket = bucket
        self.client = client

    def save(self, key: str, data: bytes) -> None:
        self.client.put_object(Bucket=self.bucket, Key=check_key(key), Body=data)

    def read(self, key: str) -> bytes:
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=check_key(key))
        except Exception as error:
            code = getattr(error, "response", {}).get("Error", {}).get("Code")
            if code in _MISSING_CODES:
                raise FileNotFoundError(key) from error
            raise
        return response["Body"].read()

    def delete(self, key: str) -> None:
        """Remove an object. Deleting a missing object is not an error."""
        self.client.delete_object(Bucket=self.bucket, Key=check_key(key))


def build_file_storage(settings: Settings) -> FileStorage:
    """Pick the storage the settings describe. A missing bucket is a startup error."""
    if settings.file_storage == "local":
        return LocalFileStorage(Path(settings.media_dir))
    if settings.file_storage == "s3":
        if not settings.s3_bucket:
            raise ValueError("FILE_STORAGE=s3 needs S3_BUCKET to be set")
        import boto3  # Imported here so local dev does not need the AWS SDK to start.

        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key_id,
            aws_secret_access_key=settings.s3_secret_access_key,
            region_name=settings.s3_region,
        )
        return S3FileStorage(bucket=settings.s3_bucket, client=client)
    raise ValueError(f"Unknown FILE_STORAGE: {settings.file_storage}")


@lru_cache
def _process_storage() -> FileStorage:
    """One storage object per process, so the S3 client is created once."""
    return build_file_storage(cached_settings())


def get_file_storage() -> FileStorage:
    """FastAPI dependency for file storage. Tests can override it."""
    return _process_storage()
