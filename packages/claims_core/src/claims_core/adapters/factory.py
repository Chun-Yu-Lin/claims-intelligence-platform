from claims_core.adapters.cassette_llm import CassetteLLMClient
from claims_core.adapters.gemini import GeminiLLMClient
from claims_core.ports import LLMClient
from claims_core.settings import CoreSettings


def build_llm_client(settings: CoreSettings) -> LLMClient:
    if settings.llm_mode == "replay":
        return CassetteLLMClient(settings.cassette_dir, mode="replay")
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set (needed for live or record mode)")
    live = GeminiLLMClient.from_api_key(settings.google_api_key)
    if settings.llm_mode == "record":
        return CassetteLLMClient(settings.cassette_dir, mode="record", inner=live)
    return live
