from collections.abc import Sequence
from pathlib import Path
from typing import Literal

from claims_core.adapters.cassette_llm import CassetteLLMClient
from claims_core.adapters.claude import ClaudeLLMClient
from claims_core.adapters.embedders import GeminiEmbedder
from claims_core.adapters.gcs_object_store import GcsObjectStore
from claims_core.adapters.gemini import GeminiLLMClient
from claims_core.adapters.local_object_store import LocalObjectStore
from claims_core.adapters.openai_llm import OpenAILLMClient
from claims_core.adapters.routing import RoutingLLMClient
from claims_core.ports import Embedder, LLMClient, ObjectStore
from claims_core.settings import CoreSettings
from claims_core.trust.prompts import PROMPT_VERSION

_PROVIDERS = (
    ("gemini-", "google_api_key", "GOOGLE_API_KEY", GeminiLLMClient),
    ("claude-", "anthropic_api_key", "ANTHROPIC_API_KEY", ClaudeLLMClient),
    ("gpt-", "openai_api_key", "OPENAI_API_KEY", OpenAILLMClient),
)


def build_object_store(settings: CoreSettings) -> ObjectStore:
    if settings.runtime == "gcp":
        return GcsObjectStore.from_settings(settings)
    return LocalObjectStore(settings.object_store_root)


def cassette_dir_for(root: Path, model: str) -> Path:
    return root / model / PROMPT_VERSION


def _gcp_project(settings: CoreSettings) -> str:
    if not settings.gcp_project:
        raise RuntimeError("GCP_PROJECT is not set (needed for RUNTIME=gcp)")
    return settings.gcp_project


def build_embedder(settings: CoreSettings) -> Embedder:
    """Query embedder for policy search: Vertex AI under gcp, the Gemini API key locally."""
    if settings.runtime == "gcp":
        return GeminiEmbedder.from_vertex(_gcp_project(settings), settings.gcp_location)
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set (needed for policy search)")
    return GeminiEmbedder.from_api_key(settings.google_api_key)


def live_client(model: str, settings: CoreSettings) -> LLMClient:
    if model.startswith("gemini-") and settings.runtime == "gcp":
        return GeminiLLMClient.from_vertex(
            _gcp_project(settings), settings.gcp_location, timeout_s=settings.extraction_timeout_s
        )
    for prefix, attr, env, cls in _PROVIDERS:
        if model.startswith(prefix):
            key = getattr(settings, attr)
            if not key:
                raise RuntimeError(f"{env} is not set (needed for {model} in live or record mode)")
            return cls.from_api_key(key, timeout_s=settings.extraction_timeout_s)
    raise ValueError(f"no adapter for model {model!r}")


def build_llm_client(
    settings: CoreSettings,
    *,
    mode: Literal["live", "record", "replay"] | None = None,
    models: Sequence[str] | None = None,
) -> LLMClient:
    """A router over one client per model: live, or wrapped in a per-model cassette."""
    mode = mode or settings.llm_mode
    names = list(models) if models is not None else [p.model for p in settings.extraction_models]
    clients: dict[str, LLMClient] = {}
    for name in names:
        directory = cassette_dir_for(settings.cassette_dir, name)
        if mode == "replay":
            clients[name] = CassetteLLMClient(directory, mode="replay")
        elif mode == "record":
            clients[name] = CassetteLLMClient(
                directory, mode="record", inner=live_client(name, settings)
            )
        else:
            clients[name] = live_client(name, settings)
    return RoutingLLMClient(clients)
