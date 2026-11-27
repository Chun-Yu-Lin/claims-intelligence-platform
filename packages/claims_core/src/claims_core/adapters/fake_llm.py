from collections.abc import Callable

from claims_core.ports import LLMRequest, LLMResponse


class FakeLLMClient:
    """Test double: `responder` returns the JSON text, or an exception to raise."""

    def __init__(self, responder: Callable[[LLMRequest], str | Exception]):
        self._responder = responder
        self.requests: list[LLMRequest] = []

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        result = self._responder(request)
        if isinstance(result, Exception):
            raise result
        return LLMResponse(text=result, input_tokens=1000, output_tokens=100, latency_ms=1)
