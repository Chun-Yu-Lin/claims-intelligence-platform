from pathlib import Path
from urllib.parse import unquote, urlparse


class LocalObjectStore:
    """Filesystem-backed ObjectStore (local runtime); GcsObjectStore is the gcp counterpart."""

    def __init__(self, root: Path):
        self._root = root.resolve()

    def _inside_root(self, path: Path) -> Path:
        resolved = path.resolve()
        if not resolved.is_relative_to(self._root):
            raise ValueError(f"path {resolved} is outside the object store root")
        return resolved

    def put(self, key: str, data: bytes) -> str:
        path = self._inside_root(self._root / key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path.as_uri()

    def get(self, uri: str) -> bytes:
        parsed = urlparse(uri)
        if parsed.scheme != "file":
            raise ValueError(f"unsupported URI scheme: {uri}")
        return self._inside_root(Path(unquote(parsed.path))).read_bytes()
