from pathlib import Path

import pytest

from claims_core.adapters.cassette_llm import CassetteLLMClient
from claims_core.adapters.claude import ClaudeLLMClient
from claims_core.adapters.factory import build_llm_client, cassette_dir_for, live_client
from claims_core.adapters.gemini import GeminiLLMClient
from claims_core.adapters.openai_llm import OpenAILLMClient
from claims_core.settings import CoreSettings
from claims_core.trust.extractor import ExtractionConfig


def _settings(**kw):
    base = dict(google_api_key="g", anthropic_api_key="a", openai_api_key="o", _env_file=None)
    return CoreSettings(**{**base, **kw})


def test_default_plans_are_the_three_models():
    plans = CoreSettings(_env_file=None).extraction_models
    assert [p.model for p in plans] == ["gemini-3.6-flash", "claude-haiku-5-5", "gpt-6-luna"]
    assert [p.temperature for p in plans] == [1.0, None, None]
    config = ExtractionConfig.from_plan(plans[1])
    assert (config.model, config.temperature) == ("claude-haiku-5-5", None)
    assert config.pricing.input_usd_per_mtok == 0.10


@pytest.mark.parametrize(
    "model,cls",
    [
        ("gemini-3.6-flash", GeminiLLMClient),
        ("claude-haiku-5-5", ClaudeLLMClient),
        ("gpt-6-luna", OpenAILLMClient),
    ],
)
def test_live_client_picks_the_adapter_by_prefix(model, cls):
    assert isinstance(live_client(model, _settings()), cls)


def test_missing_key_names_the_env_var():
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        live_client("claude-haiku-5-5", _settings(anthropic_api_key=None))


def test_unknown_prefix_raises():
    with pytest.raises(ValueError, match="no adapter"):
        live_client("llama-3", _settings())


def test_replay_needs_no_keys_and_uses_per_model_cassette_dirs(tmp_path):
    s = CoreSettings(_env_file=None, cassette_dir=tmp_path, llm_mode="replay")
    clients = build_llm_client(s)._clients
    assert set(clients) == {"gemini-3.6-flash", "claude-haiku-5-5", "gpt-6-luna"}
    assert all(isinstance(c, CassetteLLMClient) for c in clients.values())
    assert clients["gpt-6-luna"]._dir == tmp_path / "gpt-6-luna" / "extract-v2"


def test_cassette_dir_layout_matches_phase_2a():
    assert cassette_dir_for(Path("evals/cassettes"), "gemini-3.6-flash") == Path(
        "evals/cassettes/gemini-3.6-flash/extract-v2"
    )


def test_gcp_runtime_uses_vertex_for_gemini_without_an_api_key():
    s = CoreSettings(
        _env_file=None,
        runtime="gcp",
        gcp_project="p",
        gcp_location="europe-west1",
        anthropic_api_key="a",
        openai_api_key="o",
    )
    client = live_client("gemini-3.6-flash", s)
    assert isinstance(client, GeminiLLMClient)
    assert client._client._api_client.vertexai is True
    assert isinstance(live_client("claude-haiku-5-5", s), ClaudeLLMClient)


def test_gcp_runtime_needs_a_project():
    with pytest.raises(RuntimeError, match="GCP_PROJECT"):
        live_client("gemini-3.6-flash", CoreSettings(_env_file=None, runtime="gcp"))


def test_build_embedder_picks_vertex_under_gcp_and_the_api_key_locally():
    from claims_core.adapters.factory import build_embedder

    gcp = build_embedder(CoreSettings(_env_file=None, runtime="gcp", gcp_project="p"))
    assert gcp.model == "gemini-embedding-2" and gcp._client._api_client.vertexai is True
    local = build_embedder(CoreSettings(_env_file=None, google_api_key="g"))
    assert local._client._api_client.vertexai is not True
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        build_embedder(CoreSettings(_env_file=None))
