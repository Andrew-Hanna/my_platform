"""Tests for the S3-compatible file storage adapter and the storage choice (Phase 6, H6.2).

Written before the implementation. A fake S3 client is injected, so no network or AWS account is used.
"""

import io

import pytest


class FakeNoSuchKey(Exception):
    """Shaped like botocore's ClientError for a missing object."""

    def __init__(self, code: str = "NoSuchKey") -> None:
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class FakeS3Client:
    """Keeps objects in a dict, keyed by (bucket, key)."""

    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.put_calls: list[dict] = []

    def put_object(self, Bucket, Key, Body, **extra):
        self.put_calls.append({"Bucket": Bucket, "Key": Key, **extra})
        self.objects[(Bucket, Key)] = Body

    def get_object(self, Bucket, Key):
        if (Bucket, Key) not in self.objects:
            raise FakeNoSuchKey()
        return {"Body": io.BytesIO(self.objects[(Bucket, Key)])}


def test_save_puts_the_bytes_under_the_key_in_the_bucket():
    """H6.2: save() writes the file to the configured bucket under the same key the app uses."""
    from app.adapters.storage import S3FileStorage

    client = FakeS3Client()
    storage = S3FileStorage(bucket="lms-private", client=client)

    storage.save("covers/intro.png", b"\x89PNG data")

    assert client.objects[("lms-private", "covers/intro.png")] == b"\x89PNG data"


def test_save_marks_the_object_private_by_default():
    """H6.2: uploads are not given a public ACL, so the bucket stays private."""
    from app.adapters.storage import S3FileStorage

    client = FakeS3Client()
    storage = S3FileStorage(bucket="lms-private", client=client)

    storage.save("booklets/unit-1.pdf", b"%PDF-1.4")

    assert "ACL" not in client.put_calls[0]


def test_read_returns_the_same_bytes_that_were_saved():
    """H6.2: upload then download gives back exactly the bytes sent."""
    from app.adapters.storage import S3FileStorage

    storage = S3FileStorage(bucket="lms-private", client=FakeS3Client())
    storage.save("essays/42/answer.pdf", b"essay bytes")

    assert storage.read("essays/42/answer.pdf") == b"essay bytes"


def test_read_missing_key_raises_file_not_found_like_local_storage():
    """H6.2: a missing object raises FileNotFoundError, the same as LocalFileStorage, so callers (for example the cover route) keep working."""
    from app.adapters.storage import S3FileStorage

    storage = S3FileStorage(bucket="lms-private", client=FakeS3Client())

    with pytest.raises(FileNotFoundError):
        storage.read("covers/nothing.png")


def test_other_s3_errors_are_not_hidden_as_missing_files():
    """H6.2: an access or network error is raised as itself, not turned into FileNotFoundError."""
    from app.adapters.storage import S3FileStorage

    class DeniedClient(FakeS3Client):
        def get_object(self, Bucket, Key):
            raise FakeNoSuchKey("AccessDenied")

    storage = S3FileStorage(bucket="lms-private", client=DeniedClient())

    with pytest.raises(FakeNoSuchKey):
        storage.read("covers/x.png")


@pytest.mark.parametrize("key", ["../secrets.txt", "covers/../../etc", "/abs/path"])
def test_keys_that_escape_the_bucket_or_folder_are_refused_by_s3_adapter(key):
    """H6.2: keys with '..' or a leading slash are refused before any call is made."""
    from app.adapters.storage import S3FileStorage

    client = FakeS3Client()
    storage = S3FileStorage(bucket="lms-private", client=client)

    with pytest.raises(ValueError):
        storage.save(key, b"x")

    assert client.put_calls == []


@pytest.mark.parametrize("key", ["../secrets.txt", "covers/../../etc", "/abs/path"])
def test_keys_that_escape_the_folder_are_refused_by_local_storage(tmp_path, key):
    """H6.2: the local adapter has the same key rule, so dev and production behave alike."""
    from app.adapters.storage import LocalFileStorage

    storage = LocalFileStorage(tmp_path)

    with pytest.raises(ValueError):
        storage.save(key, b"x")


def test_storage_defaults_to_local_folder(monkeypatch):
    """H6.2: with no storage setting, the app keeps using the local folder (dev behaviour unchanged)."""
    from app.adapters.storage import LocalFileStorage, build_file_storage
    from app.config import Settings

    settings = Settings(database_url="postgresql://x", _env_file=None)

    assert isinstance(build_file_storage(settings), LocalFileStorage)


def test_storage_s3_needs_a_bucket_name():
    """H6.2: FILE_STORAGE=s3 without S3_BUCKET is a startup error."""
    from app.adapters.storage import build_file_storage
    from app.config import Settings

    settings = Settings(
        database_url="postgresql://x", file_storage="s3", _env_file=None
    )

    with pytest.raises(ValueError, match="S3_BUCKET"):
        build_file_storage(settings)


def test_storage_s3_is_built_from_settings():
    """H6.2: FILE_STORAGE=s3 with bucket, endpoint and keys builds the S3 adapter with those values."""
    from app.adapters.storage import S3FileStorage, build_file_storage
    from app.config import Settings

    settings = Settings(
        database_url="postgresql://x",
        file_storage="s3",
        s3_bucket="lms-private",
        s3_endpoint_url="https://account.r2.cloudflarestorage.com",
        s3_access_key_id="key-id",
        s3_secret_access_key="secret-value",
        s3_region="auto",
        _env_file=None,
    )

    storage = build_file_storage(settings)

    assert isinstance(storage, S3FileStorage)
    assert storage.bucket == "lms-private"
