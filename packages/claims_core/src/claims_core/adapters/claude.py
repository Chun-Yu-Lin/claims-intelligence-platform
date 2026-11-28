import base64
import time
from typing import Any

import anthropic

from claims_core.ports import LLMRequest, LLMResponse
from claims_core.trust.schemas import strict_schema

MAX_TOKENS = 16_000  # non-streaming ceiling; extraction outputs are a few hundred tokens


class ClaudeLLMClient:
    """LLMClient on the Anthropic Messages API; structured outputs constrain the JSON."""

    def __init__(self, client: Any):
        self._client = client

    @classmethod
    def from_api_key(cls, api_key: str, *, timeout_s: float = 120.0) -> "ClaudeLLMClient":
        # No SDK retries: extract_document already retries every call.
        return cls(anthropic.Anthropic(api_key=api_key, timeout=timeout_s, max_retries=0))

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        if request.temperature is not None:  # current API versions reject sampling parameters
            raise ValueError("Claude models take no temperature; leave it unset")
        start = time.perf_counter()
        content: list[dict[str, Any]] = []
        if request.document:
            data = base64.standard_b64encode(request.document).decode()
            kind = "document" if request.mime_type == "application/pdf" else "image"
            content.append(
                {
                    "type": kind,
                    "source": {"type": "base64", "media_type": request.mime_type, "data": data},
                }
            )
        content.append({"type": "text", "text": request.prompt})
        kwargs: dict[str, Any] = {
            "model": request.model,
            "max_tokens": MAX_TOKENS,
            "messages": [{"role": "user", "content": content}],
            "output_config": {
                "format": {"type": "json_schema", "schema": strict_schema(request.json_schema)}
            },
        }
        response = self._client.messages.create(**kwargs)
        if response.stop_reason in ("refusal", "max_tokens"):
            raise RuntimeError(f"Claude stopped with stop_reason={response.stop_reason}")
        text = next((b.text for b in response.content if b.type == "text"), "")
        return LLMResponse(
            text=text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
