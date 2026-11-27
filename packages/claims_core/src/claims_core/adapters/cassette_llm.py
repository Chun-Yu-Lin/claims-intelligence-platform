import hashlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Literal

from claims_core.ports import LLMClient, LLMRequest, LLMResponse


class CassetteMiss(KeyError):
    """Replay mode found no recording for this request."""


def _key(request: LLMRequest) -> str:
    material = {
        "model": request.model,
        "prompt": request.prompt,
        "document_sha256": hashlib.sha256(request.document).hexdigest(),
        "mime_type": request.mime_type,
        "json_schema": request.json_schema,
        "temperature": request.temperature,
        "run_index": request.run_index,
    }
    return hashlib.sha256(json.dumps(material, sort_keys=True).encode()).hexdigest()


class CassetteLLMClient:
    def __init__(
        self,
        cassette_dir: Path,
        mode: Literal["record", "replay"],
        inner: LLMClient | None = None,
    ):
        if mode == "record" and inner is None:
            raise ValueError("record mode needs an inner client")
        self._dir, self._mode, self._inner = cassette_dir, mode, inner

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        path = self._dir / f"{_key(request)}.json"
        if path.exists():  # both modes reuse a recording; record mode pays only for new calls
            return LLMResponse(**json.loads(path.read_text()))
        if self._mode == "replay":
            raise CassetteMiss(path.name)
        response = self._inner.generate_json(request)
        self._dir.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(response), indent=2))
        return response
