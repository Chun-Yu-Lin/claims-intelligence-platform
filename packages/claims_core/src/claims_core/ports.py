"""Ports: interfaces the core depends on. Adapters (local, GCP) implement them."""

from typing import Protocol


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> str:
        """Store bytes under a key and return a URI that `get` accepts."""
        ...

    def get(self, uri: str) -> bytes: ...
