import asyncio
import socket
import threading
import time

import pytest
import uvicorn
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError

from claims_core.domain.enums import ClaimStatus
from claims_core.reference import load_clauses
from claims_gateway.app import create_app
from claims_gateway.auth import parse_tokens

pytestmark = pytest.mark.integration
TOKENS = parse_tokens("core_agent:agent-tok,reviewer:rev-tok")
AGENT = {"Authorization": "Bearer agent-tok"}
REVIEWER = {"Authorization": "Bearer rev-tok"}


@pytest.fixture
def client(service):
    with TestClient(create_app(service, TOKENS)) as c:  # context manager runs the lifespan
        yield c


def test_rest_auth_and_claim_view(client, seed_checked_claim):
    claim_id = seed_checked_claim()
    assert client.get("/healthz").json() == {"ok": True}
    assert client.get(f"/api/claims/{claim_id}").status_code == 401
    body = client.get(f"/api/claims/{claim_id}", headers=REVIEWER).json()
    assert body["status"] == "CHECKED" and len(body["fields"]) == 18
    assert client.get("/api/claims/nope", headers=REVIEWER).status_code == 404
    assert client.get("/api/review/queue", headers=AGENT).status_code == 403


def test_agent_lease_and_escalate_then_reviewer_decides(client, seed_checked_claim):
    claim_id = seed_checked_claim()
    assert client.post("/api/agent/lease", headers=AGENT).json() == {"claim_id": claim_id}
    r = client.post(
        f"/api/agent/claims/{claim_id}/escalate", headers=AGENT, json={"reason": "timeout"}
    )
    assert r.json()["status"] == "IN_REVIEW"
    queue = client.get("/api/review/queue", headers=REVIEWER).json()
    assert [q["claim_id"] for q in queue] == [claim_id]
    decision = {
        "action": "OVERRIDE",
        "final_route": "DESK",
        "final_coverage": "COVERED",
        "reason": "Reviewed invoice",
    }
    r = client.post(f"/api/claims/{claim_id}/decision", headers=REVIEWER, json=decision)
    assert r.json()["status"] == "CLOSED_TRIAGE"
    r = client.post(f"/api/claims/{claim_id}/decision", headers=REVIEWER, json=decision)
    assert r.status_code == 409


@pytest.fixture
def live_url(service):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(service, TOKENS), host="127.0.0.1", port=port, log_level="warning"
        )
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=5)


def test_mcp_tools_end_to_end(live_url, seed_checked_claim, service):
    claim_id = seed_checked_claim()
    url = f"{live_url}/agent/mcp"

    async def scenario():
        async with Client(url, auth="agent-tok") as c:
            names = {t.name for t in await c.list_tools()}
            assert names == {
                "get_claim",
                "get_policy_clauses",
                "search_policy",
                "record_recommendation",
            }
            claim = (await c.call_tool("get_claim", {"claim_id": claim_id})).data
            assert claim["status"] == "CHECKED"
            clauses = (await c.call_tool("get_policy_clauses", {})).data
            assert any(cl["clause_id"] == "SEC1-EXCL-WATER" for cl in clauses["clauses"])
            water = next(cl for cl in load_clauses() if cl.clause_id == "SEC1-EXCL-WATER")
            query = f"{water.title}\n{water.text}"
            hits = (await c.call_tool("search_policy", {"query": query, "k": 3})).data
            assert hits["results"][0]["clause_id"] == "SEC1-EXCL-WATER"
            assert len(hits["results"]) == 3
            with pytest.raises(ToolError, match="unknown clause"):
                await c.call_tool(
                    "record_recommendation",
                    {
                        "claim_id": claim_id,
                        "route": "FAST_TRACK",
                        "coverage_position": "COVERED",
                        "cited_clauses": ["NOPE"],
                        "rationale": "x",
                    },
                )
            outcome = (
                await c.call_tool(
                    "record_recommendation",
                    {
                        "claim_id": claim_id,
                        "route": "FAST_TRACK",
                        "coverage_position": "COVERED",
                        "cited_clauses": ["SEC1-COV-A"],
                        "rationale": "Burst pipe.",
                    },
                )
            ).data
            assert outcome["status"] == "CLOSED_TRIAGE"
        async with Client(url, auth="rev-tok") as c:
            with pytest.raises(ToolError, match="may not search_policy"):
                await c.call_tool("search_policy", {"query": "burst pipe"})
            with pytest.raises(ToolError, match="may not record_recommendation"):
                await c.call_tool(
                    "record_recommendation",
                    {
                        "claim_id": claim_id,
                        "route": "DESK",
                        "coverage_position": "COVERED",
                        "cited_clauses": ["SEC1-COV-A"],
                        "rationale": "x",
                    },
                )

    asyncio.run(scenario())
    assert service.get_claim_view(claim_id).status == ClaimStatus.CLOSED_TRIAGE
