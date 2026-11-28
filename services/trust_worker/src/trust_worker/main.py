import socket
import time

from claims_core.adapters.factory import build_llm_client
from claims_core.adapters.local_object_store import LocalObjectStore
from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.connection import create_pool
from claims_core.db.trust_repo import TrustRepository
from claims_core.logging import configure_logging
from claims_core.settings import CoreSettings
from claims_core.trust.extractor import ExtractionConfig, Pricing
from trust_worker.worker import WorkerDeps, run_once


class TrustWorkerSettings(CoreSettings):
    poll_seconds: float = 2.0
    extraction_concurrency: int = 8


def main() -> None:
    configure_logging("trust-worker")
    s = TrustWorkerSettings()
    pool = create_pool(s.database_url)
    deps = WorkerDeps(
        pool=pool,
        claims=ClaimRepository(pool),
        trust=TrustRepository(pool),
        store=LocalObjectStore(s.object_store_root),
        llm=build_llm_client(s),
        config=ExtractionConfig(
            model=s.extraction_model,
            temperature=s.extraction_temperature,
            pricing=Pricing(s.llm_input_usd_per_mtok, s.llm_output_usd_per_mtok),
        ),
        runs_per_doc=s.extraction_runs,
        owner=f"trust-worker@{socket.gethostname()}",
        concurrency=s.extraction_concurrency,
    )
    while True:
        if not run_once(deps):
            time.sleep(s.poll_seconds)
