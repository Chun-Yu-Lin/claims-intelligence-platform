import httpx


class GatewayClient:
    """REST calls the agent loop makes outside the LLM: leasing work and escalating."""

    def __init__(self, base_url: str, token: str):
        self._http = httpx.AsyncClient(
            base_url=base_url, headers={"Authorization": f"Bearer {token}"}, timeout=10.0
        )

    async def lease(self) -> str | None:
        r = await self._http.post("/api/agent/lease")
        r.raise_for_status()
        return r.json()["claim_id"]

    async def claim_status(self, claim_id: str) -> str:
        r = await self._http.get(f"/api/claims/{claim_id}")
        r.raise_for_status()
        return r.json()["status"]

    async def escalate(self, claim_id: str, reason: str) -> str:
        r = await self._http.post(f"/api/agent/claims/{claim_id}/escalate", json={"reason": reason})
        r.raise_for_status()
        return r.json()["status"]

    async def aclose(self) -> None:
        await self._http.aclose()
