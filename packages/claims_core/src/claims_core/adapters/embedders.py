import hashlib
import json
import math
from pathlib import Path
from typing import Any, Literal

from google import genai
from google.genai import types

from claims_core.adapters.cassette_llm import CassetteMiss
from claims_core.ports import Embedder


class GeminiEmbedder:
    """One text per call: gemini-embedding-2 merges several inputs into a single vector."""

    def __init__(self, client: Any, model: str = "gemini-embedding-2", dims: int = 768):
        self._client, self.model, self._dims = client, model, dims

    @classmethod
    def from_api_key(cls, api_key: str, *, timeout_s: float = 60.0) -> "GeminiEmbedder":
        options = types.HttpOptions(timeout=int(timeout_s * 1000))
        return cls(genai.Client(api_key=api_key, http_options=options))

    @classmethod
    def from_vertex(
        cls, project: str, location: str, *, timeout_s: float = 60.0
    ) -> "GeminiEmbedder":
        options = types.HttpOptions(timeout=int(timeout_s * 1000))
        return cls(
            genai.Client(vertexai=True, project=project, location=location, http_options=options)
        )

    def embed(self, text: str) -> list[float]:
        response = self._client.models.embed_content(
            model=self.model,
            contents=[text],
            config=types.EmbedContentConfig(output_dimensionality=self._dims),
        )
        return list(response.embeddings[0].values)


class FakeEmbedder:
    """Deterministic unit vectors from a hash, for tests."""

    model = "fake-embedding"

    def __init__(self, dims: int = 64):
        self._dims = dims

    def embed(self, text: str) -> list[float]:
        raw = [
            int.from_bytes(hashlib.sha256(f"{i}:{text}".encode()).digest()[:4], "big") - 2**31
            for i in range(self._dims)
        ]
        norm = math.sqrt(sum(x * x for x in raw))
        return [x / norm for x in raw]


class CassetteEmbedder:
    """Record/replay of embeddings, keyed by model and text (like CassetteLLMClient)."""

    def __init__(
        self,
        directory: Path,
        mode: Literal["record", "replay"],
        inner: Embedder | None = None,
        model: str | None = None,
    ):
        if mode == "record" and inner is None:
            raise ValueError("record mode needs an inner embedder")
        self._dir, self._mode, self._inner = directory, mode, inner
        self.model = inner.model if inner is not None else (model or "")

    def embed(self, text: str) -> list[float]:
        key = hashlib.sha256(json.dumps([self.model, text]).encode()).hexdigest()
        path = self._dir / f"{key}.json"
        if path.exists():  # both modes reuse a recording; record mode pays only for new texts
            return json.loads(path.read_text())["vector"]
        if self._mode == "replay":
            raise CassetteMiss(path.name)
        vector = self._inner.embed(text)
        self._dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"model": self.model, "text": text, "vector": vector}))
        return vector
