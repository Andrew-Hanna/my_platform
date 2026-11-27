"""File storage behind an interface. Dev keeps files in a local folder; cloud storage can replace it later."""

from pathlib import Path
from typing import Protocol

from app.config import cached_settings


class FileStorage(Protocol):
    """Anything that can save and read private files by key."""

    def save(self, key: str, data: bytes) -> None: ...

    def read(self, key: str) -> bytes: ...


class LocalFileStorage:
    """Stores files in a folder on this machine."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def save(self, key: str, data: bytes) -> None:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def read(self, key: str) -> bytes:
        return (self.root / key).read_bytes()


def get_file_storage() -> FileStorage:
    """FastAPI dependency for file storage. Tests can override it."""
    return LocalFileStorage(Path(cached_settings().media_dir))
