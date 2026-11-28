import base64
from types import SimpleNamespace

import pytest

from claims_core.adapters.openai_llm import OpenAILLMClient
from claims_core.ports import LLMRequest
from claims_core.trust.schemas import strict_schema

SCHEMA = {"type": "object", "properties": {"a": {"type": "string"}}}


class StubResponses:
    def __init__(self, status="completed"):
        self.calls, self._status = [], status

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(
            status=self._status,
            output_text='{"a": "x"}',
            usage=SimpleNamespace(input_tokens=80, output_tokens=30),
            incomplete_details=None,
        )


def _req(document=b"%PDF-1.7", mime="application/pdf"):
    return LLMRequest(
        model="gpt-6-luna",
        prompt="Extract.",
        document=document,
        mime_type=mime,
        json_schema=SCHEMA,
    )


def test_pdf_goes_as_an_input_file_with_a_strict_schema():
    stub = StubResponses()
    resp = OpenAILLMClient(SimpleNamespace(responses=stub)).generate_json(_req())
    call = stub.calls[0]
    content = call["input"][0]["content"]
    b64 = base64.b64encode(b"%PDF-1.7").decode()
    assert content[0] == {
        "type": "input_file",
        "filename": "document.pdf",
        "file_data": f"data:application/pdf;base64,{b64}",
    }
    assert content[1] == {"type": "input_text", "text": "Extract."}
    assert call["text"] == {
        "format": {
            "type": "json_schema",
            "name": "extraction",
            "schema": strict_schema(SCHEMA),
            "strict": True,
        }
    }
    assert "temperature" not in call
    assert (resp.input_tokens, resp.output_tokens) == (80, 30)


def test_photo_goes_as_an_input_image_data_url():
    stub = StubResponses()
    OpenAILLMClient(SimpleNamespace(responses=stub)).generate_json(
        _req(document=b"\xff\xd8", mime="image/jpeg")
    )
    block = stub.calls[0]["input"][0]["content"][0]
    assert block["type"] == "input_image"
    assert block["image_url"].startswith("data:image/jpeg;base64,")


def test_incomplete_response_raises():
    client = OpenAILLMClient(SimpleNamespace(responses=StubResponses(status="incomplete")))
    with pytest.raises(RuntimeError, match="incomplete"):
        client.generate_json(_req())


def test_from_api_key_sets_timeout_and_no_sdk_retries():
    client = OpenAILLMClient.from_api_key("k", timeout_s=45)
    assert client._client.timeout == 45
    assert client._client.max_retries == 0
