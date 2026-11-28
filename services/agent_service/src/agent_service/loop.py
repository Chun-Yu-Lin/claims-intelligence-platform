import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Protocol

from google.adk.runners import Runner
from google.adk.sessions import BaseSessionService
from google.genai import types

log = logging.getLogger(__name__)
APP_NAME = "claims_triage"
USER_ID = "agent-service"


class Gateway(Protocol):
    async def claim_status(self, claim_id: str) -> str: ...
    async def escalate(self, claim_id: str, reason: str) -> str: ...


@dataclass
class ReviewUsage:
    """Token usage across one review's model calls (for cost reporting)."""

    input_tokens: int = 0
    output_tokens: int = 0
    llm_calls: int = 0


async def run_review(
    runner: Runner,
    session_service: BaseSessionService,
    claim_id: str,
    usage: ReviewUsage | None = None,
) -> str:
    session = await session_service.create_session(app_name=APP_NAME, user_id=USER_ID)
    message = types.Content(role="user", parts=[types.Part(text=f"Review claim {claim_id}.")])
    final = ""
    async for event in runner.run_async(
        user_id=USER_ID, session_id=session.id, new_message=message
    ):
        meta = getattr(event, "usage_metadata", None)
        if usage is not None and meta is not None:
            usage.llm_calls += 1
            usage.input_tokens += meta.prompt_token_count or 0
            usage.output_tokens += (meta.candidates_token_count or 0) + (
                meta.thoughts_token_count or 0
            )
        if event.is_final_response() and event.content and event.content.parts:
            final = "".join(part.text or "" for part in event.content.parts)
    return final


async def handle_claim(
    claim_id: str,
    review: Callable[[str], Awaitable[object]],
    gateway: Gateway,
    *,
    timeout_s: float,
) -> str:
    """Run one review; if the claim is still CHECKED afterwards, escalate (fail closed)."""
    reason = None
    try:
        await asyncio.wait_for(review(claim_id), timeout=timeout_s)
    except Exception as exc:
        reason = f"agent error: {type(exc).__name__}: {exc}"
        log.exception("agent review failed", extra={"extra_fields": {"claim_id": claim_id}})
    status = await gateway.claim_status(claim_id)
    if status == "CHECKED":
        return await gateway.escalate(
            claim_id, reason or "agent finished without recording a recommendation"
        )
    return status
