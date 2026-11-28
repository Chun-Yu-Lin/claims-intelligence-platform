"""Ports: interfaces the core depends on. Adapters (local, GCP) implement them."""

from dataclasses import dataclass
from typing import Any, Protocol


class ObjectStore(Protocol):
    def put(self, key: str, data: bytes) -> str:
        """Store bytes under a key and return a URI that `get` accepts."""
        ...

    def get(self, uri: str) -> bytes: ...


@dataclass(frozen=True)
class LLMRequest:
    model: str
    prompt: str
    document: bytes
    mime_type: str
    json_schema: dict[str, Any]
    temperature: float | None = None  # None: the provider's default (the parameter is left out)
    run_index: int = 1  # not sent to the model; distinguishes repeated runs


@dataclass(frozen=True)
class LLMResponse:
    text: str
    input_tokens: int
    output_tokens: int
    latency_ms: int


class LLMClient(Protocol):
    def generate_json(self, request: LLMRequest) -> LLMResponse: ...


class Embedder(Protocol):
    model: str

    def embed(self, text: str) -> list[float]: ...
