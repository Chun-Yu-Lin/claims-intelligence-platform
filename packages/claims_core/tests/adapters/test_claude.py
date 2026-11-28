import base64
from types import SimpleNamespace

import pytest

from claims_core.adapters.claude import ClaudeLLMClient
from claims_core.ports import LLMRequest
from claims_core.trust.schemas import strict_schema

SCHEMA = {
    "type": "object",
    "properties": {"a": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None}},
}


class StubMessages:
    def __init__(self, stop_reason="end_turn", text='{"a": "x"}'):
        self.calls, self._stop, self._text = [], stop_reason, text

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=self._text)],
            usage=SimpleNamespace(input_tokens=100, output_tokens=20),
            stop_reason=self._stop,
        )


def _req(document=b"%PDF-1.7", mime="application/pdf", temperature=None):
    return LLMRequest(
        model="claude-haiku-5-5",
        prompt="Extract.",
        document=document,
        mime_type=mime,
        json_schema=SCHEMA,
        temperature=temperature,
    )


def test_pdf_goes_as_a_document_block_before_the_prompt():
    stub = StubMessages()
    resp = ClaudeLLMClient(SimpleNamespace(messages=stub)).generate_json(_req())
    call = stub.calls[0]
    content = call["messages"][0]["content"]
    assert content[0] == {
        "type": "document",
        "source": {
            "type": "base64",
            "media_type": "application/pdf",
            "data": base64.standard_b64encode(b"%PDF-1.7").decode(),
        },
    }
    assert content[1] == {"type": "text", "text": "Extract."}
    assert call["output_config"] == {
        "format": {"type": "json_schema", "schema": strict_schema(SCHEMA)}
    }
    assert "temperature" not in call
    assert (resp.text, resp.input_tokens, resp.output_tokens) == ('{"a": "x"}', 100, 20)


def test_photo_goes_as_an_image_block():
    stub = StubMessages()
    ClaudeLLMClient(SimpleNamespace(messages=stub)).generate_json(
        _req(document=b"\xff\xd8", mime="image/jpeg")
    )
    block = stub.calls[0]["messages"][0]["content"][0]
    assert block["type"] == "image" and block["source"]["media_type"] == "image/jpeg"


def test_explicit_temperature_is_refused():
    client = ClaudeLLMClient(SimpleNamespace(messages=StubMessages()))
    with pytest.raises(ValueError, match="no temperature"):
        client.generate_json(_req(temperature=0.5))


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_unusable_stop_reasons_raise(stop):
    client = ClaudeLLMClient(SimpleNamespace(messages=StubMessages(stop_reason=stop)))
    with pytest.raises(RuntimeError, match=stop):
        client.generate_json(_req())


def test_from_api_key_sets_timeout_and_no_sdk_retries():
    client = ClaudeLLMClient.from_api_key("k", timeout_s=45)
    assert client._client.timeout == 45
    assert client._client.max_retries == 0
