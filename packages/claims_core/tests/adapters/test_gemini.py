from types import SimpleNamespace

from claims_core.adapters.gemini import GeminiLLMClient
from claims_core.ports import LLMRequest


class StubModels:
    def __init__(self):
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        usage = SimpleNamespace(
            prompt_token_count=10, candidates_token_count=4, thoughts_token_count=1
        )
        return SimpleNamespace(text="{}", usage_metadata=usage)


def test_temperature_none_is_left_unset():
    stub = SimpleNamespace(models=StubModels())
    req = LLMRequest(
        model="gemini-x",
        prompt="p",
        document=b"",
        mime_type="application/pdf",
        json_schema={"type": "object"},
    )
    resp = GeminiLLMClient(stub).generate_json(req)
    assert stub.models.calls[0]["config"].temperature is None
    assert resp.output_tokens == 5


def test_from_api_key_sets_a_timeout_in_milliseconds():
    client = GeminiLLMClient.from_api_key("k", timeout_s=30)
    assert client._client._api_client._http_options.timeout == 30_000
