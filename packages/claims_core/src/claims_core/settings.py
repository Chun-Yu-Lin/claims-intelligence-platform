from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class CoreSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://claims:claims@localhost:5432/claims"
    object_store_root: Path = Path("data/object_store")
    google_api_key: str | None = None
    extraction_model: str = "gemini-3.6-flash"
    extraction_runs: int = 3
    extraction_temperature: float = 1.0
    # Verify against current Gemini pricing; used only for cost reporting.
    llm_input_usd_per_mtok: float = 0.75
    llm_output_usd_per_mtok: float = 3.75
    llm_mode: Literal["live", "record", "replay"] = "live"
    cassette_dir: Path = Path("tests/cassettes")
