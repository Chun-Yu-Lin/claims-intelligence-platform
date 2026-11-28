import asyncio
import logging

from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from pydantic_settings import BaseSettings, SettingsConfigDict

from agent_service.agent import build_agent
from agent_service.gateway_client import GatewayClient
from agent_service.loop import APP_NAME, handle_claim, run_review
from claims_core.logging import configure_logging

log = logging.getLogger(__name__)


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    agent_model: str = "gemini-3.6-flash"
    gateway_url: str = "http://localhost:8000"
    gateway_mcp_url: str = "http://localhost:8000/agent/mcp"
    agent_token: str = "dev-agent-token"
    poll_seconds: float = 2.0
    review_timeout_seconds: float = 120.0
    agent_llm_timeout_s: float = 60.0
    agent_llm_attempts: int = 3


async def amain() -> None:
    s = AgentSettings()
    agent, toolset = build_agent(
        s.agent_model,
        s.gateway_mcp_url,
        s.agent_token,
        timeout_s=s.agent_llm_timeout_s,
        attempts=s.agent_llm_attempts,
    )
    sessions = InMemorySessionService()
    runner = Runner(agent=agent, app_name=APP_NAME, session_service=sessions)
    gateway = GatewayClient(s.gateway_url, s.agent_token)

    async def review(claim_id: str) -> str:
        return await run_review(runner, sessions, claim_id)

    try:
        while True:
            claim_id = await gateway.lease()
            if claim_id is None:
                await asyncio.sleep(s.poll_seconds)
                continue
            status = await handle_claim(
                claim_id, review, gateway, timeout_s=s.review_timeout_seconds
            )
            log.info(
                "claim reviewed", extra={"extra_fields": {"claim_id": claim_id, "status": status}}
            )
    finally:
        await toolset.close()
        await gateway.aclose()


def main() -> None:
    configure_logging("agent-service")
    asyncio.run(amain())
