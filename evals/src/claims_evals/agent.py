"""Agent route, coverage and citation eval, with N-run consistency (Phase 2b §4.3, Phase 3 §5.2).

Each run rebuilds the slice from scratch in a testcontainer Postgres:
1. ingest the split;
2. the trust worker replays extraction from cassettes (free);
3. an in-process gateway serves REST and MCP on a local port;
4. the real ADK agent reviews every claim with live Gemini.

One row per (claim, run) is appended to runs.jsonl, and the report is regenerated from that file.
"""

import argparse
import asyncio
import json
import os
import socket
import tempfile
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

TARGETS = {
    "auto_route_share": 0.50,
    "wrong_auto_routes": 0.02,
    "consistency": 0.95,
    "majority_agreement": 0.90,
    "citation_accuracy": 0.90,  # Phase 3 spec §5.2
}  # domain spec §1.4
ESCALATED = ("ESCALATED", "ESCALATED")
STRAIGHT_THROUGH_STATUSES = ("CLOSED_TRIAGE", "QA_SAMPLED")


@dataclass(frozen=True)
class AgentRow:
    claim_id: str
    split: str
    scenario: str
    run: int
    recorded: bool  # False: the agent left no recommendation and the claim was escalated
    route: str | None
    coverage: str | None
    cited_clauses: list[str]
    straight_through: bool
    status: str
    gold_route: str
    gold_coverage: str
    accepted_routes: list[str]
    accepted_coverages: list[str]
    input_tokens: int
    output_tokens: int
    gold_clauses: list[str] = field(default_factory=list)  # empty in agent-v3 rows


def _decision(r: AgentRow) -> tuple[str, str]:
    return (r.route, r.coverage) if r.recorded else ESCALATED


def _accepted(r: AgentRow, decision: tuple[str, str]) -> bool:
    return decision[0] in r.accepted_routes and decision[1] in r.accepted_coverages


def score(
    rows: Sequence[AgentRow], *, input_usd: float = 0.75, output_usd: float = 3.75
) -> dict[str, Any]:
    n = len(rows)
    by_claim: dict[str, list[AgentRow]] = defaultdict(list)
    for r in rows:
        by_claim[r.claim_id].append(r)
    straight = [r for r in rows if r.straight_through]
    wrong = [r for r in straight if r.gold_route != "FAST_TRACK" or r.gold_coverage != "COVERED"]
    gold_fast = [r for r in rows if r.gold_route == "FAST_TRACK"]
    cited_rows = [r for r in rows if r.gold_clauses]
    consistent = majority_ok = 0
    for runs in by_claim.values():
        decisions = [_decision(r) for r in runs]
        consistent += len(set(decisions)) == 1
        top = Counter(decisions).most_common(1)[0][0]
        majority_ok += _accepted(runs[0], top)
    by_scenario: dict[str, list[AgentRow]] = defaultdict(list)
    for r in rows:
        by_scenario[r.scenario].append(r)
    citations = (  # agent-v3 rows carry no gold clauses, so their reports stay unchanged
        {
            "citation_accuracy": sum(
                r.recorded and set(r.gold_clauses) <= set(r.cited_clauses) for r in cited_rows
            )
            / len(cited_rows),
            "extra_citations": sum(
                bool(set(r.cited_clauses) - set(r.gold_clauses)) for r in cited_rows
            )
            / len(cited_rows),
        }
        if cited_rows
        else {}
    )
    return citations | {
        "n_claims": len(by_claim),
        "runs": max(r.run for r in rows) - min(r.run for r in rows) + 1 if rows else 0,
        "route_accuracy": sum(r.recorded and r.route in r.accepted_routes for r in rows) / n,
        "coverage_accuracy": sum(r.recorded and r.coverage in r.accepted_coverages for r in rows)
        / n,
        "auto_route_share": len(straight) / n,
        "wrong_auto_routes": len(wrong) / len(straight) if straight else 0.0,
        "auto_route_ceiling": len(gold_fast) / n,
        "auto_route_recall": (
            sum(r.straight_through for r in gold_fast) / len(gold_fast) if gold_fast else None
        ),
        "escalations": sum(not r.recorded for r in rows),
        "consistency": consistent / len(by_claim),
        "majority_agreement": majority_ok / len(by_claim),
        "agent_cost_per_claim_usd": sum(
            r.input_tokens * input_usd + r.output_tokens * output_usd for r in rows
        )
        / 1e6
        / n,
        "by_scenario": {
            s: {
                "n": len(v),
                "accepted": sum(r.recorded and _accepted(r, _decision(r)) for r in v) / len(v),
                "straight_through": sum(r.straight_through for r in v) / len(v),
            }
            for s, v in sorted(by_scenario.items())
        },
    }


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def to_markdown(
    report: dict[str, Any],
    *,
    split: str,
    gate: dict[str, Any],
    title: str,
    prompt_version: str,
) -> str:
    t = TARGETS
    lines = [
        f"# {title} agent eval ({split} split)",
        "",
        f"- {report['n_claims']} claims × {report['runs']} run(s); prompt `{prompt_version}`; gate "
        f"min_agreement {gate['min_agreement']:.4g}, max_amount {gate['max_amount']:,.0f} USD",
        f"- Agent cost per claim review: ${report['agent_cost_per_claim_usd']:.4f}",
        "- Accepted set: the gold route and coverage, plus DESK / NEEDS_INFO when the mess "
        "removed a gate-critical fact",
        "",
        "| Metric | Value | Target |",
        "|---|---|---|",
        f"| Route accuracy (accepted set) | {_pct(report['route_accuracy'])} | |",
        f"| Coverage accuracy (accepted set) | {_pct(report['coverage_accuracy'])} | |",
    ]
    if report.get("citation_accuracy") is not None:
        lines += [
            f"| Citation accuracy (all gold clauses cited) | "
            f"{_pct(report['citation_accuracy'])} | ≥{t['citation_accuracy']:.0%} |",
            f"| Extra citations (outside the gold set) | {_pct(report['extra_citations'])} | |",
        ]
    lines += [
        f"| Auto-route share | {_pct(report['auto_route_share'])} | ≥{t['auto_route_share']:.0%} |",
        f"| Dataset ceiling (gold FAST_TRACK share) | {_pct(report['auto_route_ceiling'])} | |",
        f"| Auto-route recall (of gold FAST_TRACK) | {_pct(report['auto_route_recall'])} | |",
        f"| Wrong auto-routes | {_pct(report['wrong_auto_routes'])} | "
        f"≤{t['wrong_auto_routes']:.0%} |",
        f"| Escalations (no recommendation) | {report['escalations']} | |",
    ]
    if report["runs"] > 1:
        lines += [
            f"| Identical across runs | {_pct(report['consistency'])} | ≥{t['consistency']:.0%} |",
            f"| Majority agrees with gold | {_pct(report['majority_agreement'])} | "
            f"≥{t['majority_agreement']:.0%} |",
        ]
    lines += [
        "",
        "## By scenario",
        "",
        "| Scenario | Reviews | Accepted | Straight-through |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {s} | {v['n']} | {_pct(v['accepted'])} | {_pct(v['straight_through'])} |"
        for s, v in report["by_scenario"].items()
    ]
    return "\n".join(lines) + "\n"


# --- harness -------------------------------------------------------------------------------


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _truncate(url: str) -> None:
    import psycopg

    with psycopg.connect(url, autocommit=True) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
            )
        ]
        if tables:
            conn.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE")


def _seed(url: str, pool, store, data_dir: Path, split: str, limit: int | None, settings) -> None:
    """Fresh database, the split ingested, and extraction replayed to CHECKED (no model calls)."""
    from claims_core.adapters.factory import build_llm_client
    from claims_core.db.claims_repo import ClaimRepository
    from claims_core.db.trust_repo import TrustRepository
    from claims_core.ingest import ingest
    from claims_core.trust.extractor import ExtractionConfig
    from trust_worker.worker import WorkerDeps, run_once

    _truncate(url)
    ingest(data_dir, pool=pool, store=store, split=split, limit=limit)
    deps = WorkerDeps(
        pool=pool,
        claims=ClaimRepository(pool),
        trust=TrustRepository(pool),
        store=store,
        llm=build_llm_client(settings, mode="replay"),
        configs=[ExtractionConfig.from_plan(p) for p in settings.extraction_models],
        owner="eval-worker",
        concurrency=8,
    )
    while run_once(deps):
        pass
    with pool.connection() as conn:  # a missing recording must fail loudly, not vote "failed"
        docs = conn.execute("SELECT count(*) AS n FROM documents").fetchone()["n"]
        saved = conn.execute("SELECT count(*) AS n FROM extraction_runs").fetchone()["n"]
    if saved != docs * len(deps.configs):
        raise RuntimeError(
            f"replay incomplete: {saved} extraction runs for {docs} documents x "
            f"{len(deps.configs)} models (record the missing cassettes first)"
        )


async def _review_all(
    base_url: str, token: str, agent_settings, concurrency: int
) -> dict[str, Any]:
    """Agent workers lease and review claims until the queue is empty, as agent-service does."""
    from google.adk.runners import Runner
    from google.adk.sessions import InMemorySessionService

    from agent_service.agent import build_agent
    from agent_service.gateway_client import GatewayClient
    from agent_service.loop import APP_NAME, ReviewUsage, handle_claim, run_review

    usage: dict[str, ReviewUsage] = {}

    async def worker() -> None:
        agent, toolset = build_agent(
            agent_settings.agent_model,
            f"{base_url}/agent/mcp",
            token,
            timeout_s=agent_settings.agent_llm_timeout_s,
            attempts=agent_settings.agent_llm_attempts,
        )
        sessions = InMemorySessionService()
        runner = Runner(agent=agent, app_name=APP_NAME, session_service=sessions)
        gateway = GatewayClient(base_url, token)
        try:
            while (claim_id := await gateway.lease()) is not None:
                u = usage[claim_id] = ReviewUsage()

                async def review(cid: str, u: ReviewUsage = u) -> str:
                    return await run_review(runner, sessions, cid, u)

                await handle_claim(
                    claim_id, review, gateway, timeout_s=agent_settings.review_timeout_seconds
                )
        finally:
            await toolset.close()
            await gateway.aclose()

    await asyncio.gather(*(worker() for _ in range(concurrency)))
    return usage


def run_split(
    data_dir: Path,
    split: str,
    *,
    runs: int,
    concurrency: int,
    limit: int | None,
    gate_min_agreement: float,
    gate_max_amount: float,
    start_run: int = 1,
    progress: Callable[[str], None] = print,
) -> list[AgentRow]:
    import uvicorn
    from testcontainers.community.postgres import PostgresContainer

    from agent_service.main import AgentSettings
    from claims_core.adapters.embedders import GeminiEmbedder
    from claims_core.adapters.local_object_store import LocalObjectStore
    from claims_core.db.claims_repo import ClaimRepository
    from claims_core.db.connection import create_pool
    from claims_core.db.decision_repo import DecisionRepository
    from claims_core.db.migrate import migrate
    from claims_core.retrieval import PolicyIndex
    from claims_core.settings import CoreSettings
    from claims_evals.extraction import load_split
    from claims_gateway.app import create_app
    from claims_gateway.auth import parse_tokens
    from claims_gateway.gates import GateConfig
    from claims_gateway.service import ClaimsService
    from synthdata.truth import TruthClaim

    settings = CoreSettings()
    agent_settings = AgentSettings()
    if settings.google_api_key:  # ADK reads the key from the environment, not from .env
        os.environ.setdefault("GOOGLE_API_KEY", settings.google_api_key)
    token = "eval-agent-token"
    entries = load_split(data_dir, split)[:limit]
    truths = {
        e["claim_id"]: TruthClaim.model_validate_json((data_dir / e["truth_path"]).read_text())
        for e in entries
    }
    rows: list[AgentRow] = []
    with (
        PostgresContainer("postgres:17", driver=None) as pg,
        tempfile.TemporaryDirectory() as tmp,
    ):
        url = pg.get_connection_url()
        migrate(url)
        pool = create_pool(url)
        store = LocalObjectStore(Path(tmp))
        service = ClaimsService(
            pool=pool,
            gate_config=GateConfig(min_agreement=gate_min_agreement, max_amount=gate_max_amount),
            qa_sample_rate=0.0,
            rng=lambda: 0.99,
            policy_index=PolicyIndex.load(GeminiEmbedder.from_api_key(settings.google_api_key)),
        )
        app = create_app(service, parse_tokens(f"core_agent:{token}"))
        port = _free_port()
        server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        )
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        while not server.started:
            time.sleep(0.05)
        try:
            claims, decisions = ClaimRepository(pool), DecisionRepository(pool)
            for run in range(start_run, start_run + runs):
                _seed(url, pool, store, data_dir, split, limit, settings)
                usage = asyncio.run(
                    _review_all(f"http://127.0.0.1:{port}", token, agent_settings, concurrency)
                )
                for cid, truth in truths.items():
                    stored = decisions.latest_recommendation(cid)
                    rec = stored.recommendation if stored else None
                    status = str(claims.get_claim(cid).status)
                    u = usage.get(cid)
                    rows.append(
                        AgentRow(
                            claim_id=cid,
                            split=split,
                            scenario=truth.scenario.value,
                            run=run,
                            recorded=rec is not None,
                            route=rec.route.value if rec else None,
                            coverage=rec.coverage_position.value if rec else None,
                            cited_clauses=list(rec.cited_clauses) if rec else [],
                            straight_through=status in STRAIGHT_THROUGH_STATUSES,
                            status=status,
                            gold_route=truth.gold_route.value,
                            gold_coverage=truth.gold_coverage.value,
                            accepted_routes=sorted(r.value for r in truth.accepted_routes()),
                            accepted_coverages=sorted(c.value for c in truth.accepted_coverages()),
                            input_tokens=u.input_tokens if u else 0,
                            output_tokens=u.output_tokens if u else 0,
                            gold_clauses=list(truth.gold_clauses),
                        )
                    )
                progress(f"run {run} done: {len(truths)} claims")
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            pool.close()
    return rows


def main() -> None:
    from agent_service.agent import AGENT_PROMPT_VERSION
    from claims_core.settings import CoreSettings
    from claims_gateway.main import GatewaySettings

    parser = argparse.ArgumentParser(description="Agent route/coverage and consistency eval")
    parser.add_argument("--data-dir", type=Path, default=Path("data/synth/v2"))
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--report-only", action="store_true", help="re-score runs.jsonl offline")
    parser.add_argument("--prompt-version", default=AGENT_PROMPT_VERSION)
    parser.add_argument("--report-prefix", default="phase3")
    parser.add_argument("--results-root", type=Path, default=Path("evals/results"))
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    args = parser.parse_args()

    gate = GatewaySettings()
    if not args.report_only and args.prompt_version != AGENT_PROMPT_VERSION:
        raise SystemExit("live runs use the current agent prompt; use --report-only for others")
    path = args.results_root / "agent" / args.split / args.prompt_version / "runs.jsonl"
    existing = (
        [AgentRow(**json.loads(x)) for x in path.read_text().splitlines()] if path.exists() else []
    )
    if not args.report_only:
        start = max((r.run for r in existing), default=0) + 1
        new = run_split(
            args.data_dir,
            args.split,
            runs=args.runs,
            concurrency=args.concurrency,
            limit=args.limit,
            gate_min_agreement=gate.gate_min_agreement,
            gate_max_amount=gate.gate_max_amount,
            start_run=start,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.writelines(json.dumps(asdict(r)) + "\n" for r in new)
        existing += new
    primary = CoreSettings().extraction_models[0]
    report = score(
        existing, input_usd=primary.input_usd_per_mtok, output_usd=primary.output_usd_per_mtok
    )
    gate_info = {"min_agreement": gate.gate_min_agreement, "max_amount": gate.gate_max_amount}
    args.reports_root.mkdir(parents=True, exist_ok=True)
    stem = args.reports_root / f"{args.report_prefix}-agent-{args.split}"
    title = args.report_prefix.replace("phase", "Phase ")
    md = to_markdown(
        report, split=args.split, gate=gate_info, title=title, prompt_version=args.prompt_version
    )
    stem.with_suffix(".json").write_text(json.dumps({**report, "gate": gate_info}, indent=2))
    stem.with_suffix(".md").write_text(md)
    print(md)
