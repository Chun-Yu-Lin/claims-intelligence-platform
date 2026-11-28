from types import SimpleNamespace

import pytest

from claims_core.adapters.cassette_llm import CassetteMiss
from claims_core.adapters.embedders import CassetteEmbedder, FakeEmbedder, GeminiEmbedder


def test_fake_embedder_is_deterministic_and_normalised():
    e = FakeEmbedder(dims=16)
    a, b = e.embed("burst pipe"), e.embed("burst pipe")
    assert a == b and len(a) == 16
    assert abs(sum(x * x for x in a) - 1.0) < 1e-9
    assert e.embed("seepage") != a


def test_gemini_embedder_sends_one_text_with_768_dims():
    calls = []

    def embed_content(**kw):
        calls.append(kw)
        return SimpleNamespace(embeddings=[SimpleNamespace(values=[0.1, 0.2])])

    e = GeminiEmbedder(SimpleNamespace(models=SimpleNamespace(embed_content=embed_content)))
    assert e.embed("pipe burst") == [0.1, 0.2]
    assert calls[0]["model"] == "gemini-embedding-2"
    assert calls[0]["contents"] == ["pipe burst"]
    assert calls[0]["config"].output_dimensionality == 768


def test_cassette_records_then_replays(tmp_path):
    inner = FakeEmbedder()
    rec = CassetteEmbedder(tmp_path, mode="record", inner=inner)
    vec = rec.embed("sewer backup")
    replay = CassetteEmbedder(tmp_path, mode="replay", model=inner.model)
    assert replay.embed("sewer backup") == vec
    assert replay.model == "fake-embedding"
    with pytest.raises(CassetteMiss):
        replay.embed("never recorded")
