import base64
import time
from typing import Any

import openai

from claims_core.ports import LLMRequest, LLMResponse
from claims_core.trust.schemas import strict_schema


class OpenAILLMClient:
    """LLMClient on the OpenAI Responses API, with strict JSON-schema structured output."""

    def __init__(self, client: Any):
        self._client = client

    @classmethod
    def from_api_key(cls, api_key: str, *, timeout_s: float = 120.0) -> "OpenAILLMClient":
        # No SDK retries: extract_document already retries every call.
        return cls(openai.OpenAI(api_key=api_key, timeout=timeout_s, max_retries=0))

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        start = time.perf_counter()
        content: list[dict[str, Any]] = []
        if request.document:
            b64 = base64.b64encode(request.document).decode()
            url = f"data:{request.mime_type};base64,{b64}"
            if request.mime_type == "application/pdf":
                content.append({"type": "input_file", "filename": "document.pdf", "file_data": url})
            else:
                content.append({"type": "input_image", "image_url": url})
        content.append({"type": "input_text", "text": request.prompt})
        kwargs: dict[str, Any] = {
            "model": request.model,
            "input": [{"role": "user", "content": content}],
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "extraction",
                    "schema": strict_schema(request.json_schema),
                    "strict": True,
                }
            },
        }
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        response = self._client.responses.create(**kwargs)
        if response.status != "completed":
            raise RuntimeError(
                f"OpenAI response {response.status}: {response.incomplete_details!r}"
            )
        return LLMResponse(
            text=response.output_text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
