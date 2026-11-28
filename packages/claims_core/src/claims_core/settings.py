from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelPlan(BaseModel):
    """One extraction voter: a model, its temperature (None = provider default) and its prices."""

    model: str
    temperature: float | None = None
    input_usd_per_mtok: float
    output_usd_per_mtok: float


DEFAULT_EXTRACTION_MODELS = (
    # Gemini keeps temperature 1.0 explicitly (its default) so the Phase 2a cassette keys hold.
    ModelPlan(
        model="gemini-3.6-flash",
        temperature=1.0,
        input_usd_per_mtok=0.75,
        output_usd_per_mtok=3.75,
    ),
    ModelPlan(model="claude-haiku-5-5", input_usd_per_mtok=0.10, output_usd_per_mtok=0.50),
    ModelPlan(model="gpt-6-luna", input_usd_per_mtok=0.10, output_usd_per_mtok=0.50),
)


class CoreSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://claims:claims@localhost:5432/claims"
    object_store_root: Path = Path("data/object_store")
    runtime: Literal["local", "gcp"] = "local"  # gcp: Cloud Storage and Vertex AI Gemini
    gcp_project: str | None = None
    gcp_location: str = "europe-west1"
    gcs_bucket: str | None = None
    google_api_key: str | None = None
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    # Prices are used only for cost reporting; verify them against each provider's pricing page.
    extraction_models: list[ModelPlan] = Field(
        default_factory=lambda: list(DEFAULT_EXTRACTION_MODELS)
    )
    extraction_timeout_s: float = 120.0
    llm_mode: Literal["live", "record", "replay"] = "live"
    cassette_dir: Path = Path("evals/cassettes")
