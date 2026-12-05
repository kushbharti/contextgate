"""Raw file storage on the local disk.

Callers pass a storage key made only of IDs. The key is checked so it can never point
outside the storage folder. A cloud storage class can replace this one later.
"""

import os
import shutil
from functools import lru_cache
from pathlib import Path

from contextgate.core.config import get_settings


class LocalFileStorage:
    def __init__(self, root: Path) -> None:
        self._root = root.resolve()

    def _resolve(self, key: str) -> Path:
        path = (self._root / key).resolve()
        if not path.is_relative_to(self._root):
            raise ValueError("Invalid storage key.")
        return path

    def save(self, key: str, data: bytes) -> None:
        """Write the file to a temporary name first, then rename it into place."""
        path = self._resolve(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = path.with_name(path.name + ".tmp")
        temp_path.write_bytes(data)
        os.replace(temp_path, path)

    def read(self, key: str) -> bytes:
        return self._resolve(key).read_bytes()

    def delete(self, key: str) -> None:
        self._resolve(key).unlink(missing_ok=True)
    
    def delete_tree(self, prefix: str) -> None:
        """Remove a folder and everything inside it. Used when a document is deleted."""
        path = self._resolve(prefix)
        if path == self._root:
            raise ValueError("Refusing to delete the storage root.")
        if path.exists():
            shutil.rmtree(path)


@lru_cache
def get_storage() -> LocalFileStorage:
    """Return the storage used by the application."""
    return LocalFileStorage(get_settings().storage_dir)