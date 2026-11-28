import pytest

from claims_core.adapters.fake_llm import FakeLLMClient
from claims_core.adapters.routing import RoutingLLMClient
from claims_core.ports import LLMRequest


def _req(model):
    return LLMRequest(
        model=model, prompt="p", document=b"", mime_type="application/pdf", json_schema={}
    )


def test_routes_by_exact_model_name():
    a, b = FakeLLMClient(lambda r: "a"), FakeLLMClient(lambda r: "b")
    router = RoutingLLMClient({"m-a": a, "m-b": b})
    assert router.generate_json(_req("m-b")).text == "b"
    assert len(a.requests) == 0


def test_unknown_model_raises():
    with pytest.raises(ValueError, match="no LLM client for model 'zzz'"):
        RoutingLLMClient({}).generate_json(_req("zzz"))
