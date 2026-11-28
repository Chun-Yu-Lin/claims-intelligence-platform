from collections.abc import Mapping

from claims_core.ports import LLMClient, LLMRequest, LLMResponse


class RoutingLLMClient:
    """Sends each request to the client registered for its model."""

    def __init__(self, clients: Mapping[str, LLMClient]):
        self._clients = dict(clients)

    def generate_json(self, request: LLMRequest) -> LLMResponse:
        client = self._clients.get(request.model)
        if client is None:
            raise ValueError(f"no LLM client for model {request.model!r}")
        return client.generate_json(request)
