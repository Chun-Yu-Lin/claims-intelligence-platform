import asyncio

from agent_service.loop import handle_claim


class FakeGateway:
    def __init__(self, status_after_review: str):
        self.status = "CHECKED"
        self._after = status_after_review
        self.escalations: list[tuple[str, str]] = []

    async def claim_status(self, claim_id: str) -> str:
        return self.status

    async def escalate(self, claim_id: str, reason: str) -> str:
        self.escalations.append((claim_id, reason))
        self.status = "IN_REVIEW"
        return self.status


def test_successful_review_does_not_escalate():
    gw = FakeGateway("CLOSED_TRIAGE")

    async def review(claim_id):
        gw.status = gw._after

    assert asyncio.run(handle_claim("CLM-1", review, gw, timeout_s=5)) == "CLOSED_TRIAGE"
    assert gw.escalations == []


def test_agent_exception_escalates_with_reason():
    gw = FakeGateway("unused")

    async def review(claim_id):
        raise RuntimeError("MCP connection refused")

    assert asyncio.run(handle_claim("CLM-1", review, gw, timeout_s=5)) == "IN_REVIEW"
    assert "MCP connection refused" in gw.escalations[0][1]


def test_agent_that_never_records_escalates():
    gw = FakeGateway("unused")

    async def review(claim_id):
        return "I think it's covered."  # but never called record_recommendation

    assert asyncio.run(handle_claim("CLM-1", review, gw, timeout_s=5)) == "IN_REVIEW"
    assert "without recording" in gw.escalations[0][1]


def test_timeout_escalates():
    gw = FakeGateway("unused")

    async def review(claim_id):
        await asyncio.sleep(10)

    assert asyncio.run(handle_claim("CLM-1", review, gw, timeout_s=0.05)) == "IN_REVIEW"
    assert "TimeoutError" in gw.escalations[0][1]
