import time

from google import genai
from google.genai import types

from claims_core.ports import LLMRequest, LLMResponse


class GeminiLLMClient:
    """LLMClient on the Gemini API. The same SDK targets Vertex AI in Phase 4."""

    def __init__(self, client: genai.Client):
        self._client = client

    @classmethod
    def from_api_key(cls, api_key: str, *, timeout_s: float = 120.0) -> "GeminiLLMClient":
        # No SDK retries: extract_document already retries every call.
        options = types.HttpOptions(timeout=int(timeout_s * 1000))
        return cls(genai.Client(api_key=api_key, http_options=options))

    @classmethod
    def from_vertex(
        cls, project: str, location: str, *, timeout_s: float = 120.0
    ) -> "GeminiLLMClient":
        """Gemini through Vertex AI (gcp runtime); credentials come from Workload Identity."""
        options = types.HttpOptions(timeout=int(timeout_s * 1000))
        return cls(
            genai.Client(vertexai=True, project=project, location=location, http_options=options)
        )

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        start = time.perf_counter()
        contents: list = [request.prompt]
        if request.document:  # text-only requests (e.g. narrative writing) send no document
            contents.insert(
                0, types.Part.from_bytes(data=request.document, mime_type=request.mime_type)
            )
        response = self._client.models.generate_content(
            model=request.model,
            contents=contents,
            config=types.GenerateContentConfig(
                temperature=request.temperature,
                response_mime_type="application/json",
                response_json_schema=request.json_schema,
            ),
        )
        usage = response.usage_metadata
        input_tokens = (usage.prompt_token_count or 0) if usage else 0
        output_tokens = (
            (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0) if usage else 0
        )
        return LLMResponse(
            text=response.text or "",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=int((time.perf_counter() - start) * 1000),
        )
