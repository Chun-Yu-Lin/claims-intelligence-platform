import uvicorn

from claims_core.adapters.embedders import GeminiEmbedder
from claims_core.db.connection import create_pool
from claims_core.logging import configure_logging
from claims_core.retrieval import PolicyIndex
from claims_core.settings import CoreSettings
from claims_gateway.app import create_app
from claims_gateway.auth import parse_tokens
from claims_gateway.gates import GateConfig
from claims_gateway.service import ClaimsService


class GatewaySettings(CoreSettings):
    gateway_tokens: str = "core_agent:dev-agent-token,reviewer:dev-reviewer-token"
    gate_min_agreement: float = 1.0  # chosen on dev: evals/reports/phase2b-thresholds-dev.md
    gate_max_amount: float = 10_000.0
    gate_risk_enabled: bool = False
    qa_sample_rate: float = 0.1
    cors_origins: str = "http://localhost:5173"
    host: str = "0.0.0.0"
    port: int = 8000


def build_app():
    s = GatewaySettings()
    index = None
    if s.google_api_key:  # search_policy needs live query embeddings
        index = PolicyIndex.load(GeminiEmbedder.from_api_key(s.google_api_key))
    service = ClaimsService(
        pool=create_pool(s.database_url),
        gate_config=GateConfig(
            min_agreement=s.gate_min_agreement,
            max_amount=s.gate_max_amount,
            risk_gate_enabled=s.gate_risk_enabled,
        ),
        qa_sample_rate=s.qa_sample_rate,
        policy_index=index,
    )
    return create_app(
        service,
        parse_tokens(s.gateway_tokens),
        cors_origins=[o.strip() for o in s.cors_origins.split(",")],
    )


def main() -> None:
    configure_logging("claims-gateway")
    s = GatewaySettings()
    uvicorn.run("claims_gateway.main:build_app", factory=True, host=s.host, port=s.port)
