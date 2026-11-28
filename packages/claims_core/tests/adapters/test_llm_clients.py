from types import SimpleNamespace

import pytest

from claims_core.adapters.cassette_llm import CassetteLLMClient, CassetteMiss
from claims_core.adapters.fake_llm import FakeLLMClient
from claims_core.adapters.gemini import GeminiLLMClient
from claims_core.ports import LLMRequest


def request(run_index: int = 1) -> LLMRequest:
    return LLMRequest(
        model="gemini-test",
        prompt="extract",
        document=b"%PDF",
        mime_type="application/pdf",
        json_schema={"type": "object"},
        temperature=1.0,
        run_index=run_index,
    )


def test_fake_client_records_requests_and_can_raise():
    fake = FakeLLMClient(lambda req: '{"a": 1}' if req.run_index == 1 else TimeoutError("t"))
    assert fake.generate_json(request(1)).text == '{"a": 1}'
    with pytest.raises(TimeoutError):
        fake.generate_json(request(2))
    assert [r.run_index for r in fake.requests] == [1, 2]


def test_cassette_records_then_replays_per_run_index(tmp_path):
    inner = FakeLLMClient(lambda req: f'{{"run": {req.run_index}}}')
    recorder = CassetteLLMClient(tmp_path, mode="record", inner=inner)
    recorder.generate_json(request(1))
    recorder.generate_json(request(2))

    replay = CassetteLLMClient(tmp_path, mode="replay")
    assert replay.generate_json(request(1)).text == '{"run": 1}'
    assert replay.generate_json(request(2)).text == '{"run": 2}'
    with pytest.raises(CassetteMiss):
        replay.generate_json(request(3))


def test_gemini_adapter_sends_pdf_schema_and_reads_usage():
    captured = {}

    def generate_content(**kwargs):
        captured.update(kwargs)
        usage = SimpleNamespace(
            prompt_token_count=1200, candidates_token_count=80, thoughts_token_count=20
        )
        return SimpleNamespace(text='{"ok": true}', usage_metadata=usage)

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    resp = GeminiLLMClient(client).generate_json(request())

    assert resp.text == '{"ok": true}'
    assert (resp.input_tokens, resp.output_tokens) == (1200, 100)
    assert captured["model"] == "gemini-test"
    config = captured["config"]
    assert config.response_mime_type == "application/json"
    assert config.response_json_schema == {"type": "object"}
    assert config.temperature == 1.0
    assert captured["contents"][0].inline_data.mime_type == "application/pdf"


def test_gemini_adapter_sends_text_only_when_document_is_empty():
    captured = {}

    def generate_content(**kwargs):
        captured.update(kwargs)
        return SimpleNamespace(text='{"text": "hi"}', usage_metadata=None)

    client = SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))
    req = LLMRequest(
        model="m",
        prompt="write",
        document=b"",
        mime_type="text/plain",
        json_schema={"type": "object"},
        temperature=1.0,
    )
    assert GeminiLLMClient(client).generate_json(req).text == '{"text": "hi"}'
    assert captured["contents"] == ["write"]


def test_record_mode_reuses_existing_recordings(tmp_path):
    CassetteLLMClient(
        tmp_path, mode="record", inner=FakeLLMClient(lambda req: '{"run": 1}')
    ).generate_json(request(1))
    second = FakeLLMClient(lambda req: '{"run": 2}')
    resp = CassetteLLMClient(tmp_path, mode="record", inner=second).generate_json(request(1))
    assert resp.text == '{"run": 1}' and second.requests == []
