"""Retrieval recall@k over labelled policy queries (Phase 3 spec §5.1).

Query embeddings go through CassetteEmbedder: `record` pays for new queries only; `replay` is
free and offline. Clause vectors come from the committed policy index.
"""

import argparse
import json
from pathlib import Path
from typing import Any

TARGET = 0.90


def recall_at_k(results: dict[str, list[str]], queries: list[dict], k: int) -> dict[str, Any]:
    """A query is a hit only if every one of its relevant clauses is in the top k."""
    misses = []
    for q in queries:
        top = results[q["query"]][:k]
        if not set(q["relevant"]) <= set(top):
            misses.append({"query": q["query"], "relevant": q["relevant"], "top": top})
    n = len(queries)
    hits = n - len(misses)
    return {"k": k, "n": n, "hits": hits, "recall": hits / n, "misses": misses}


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Phase 3 retrieval eval",
        "",
        f"- {report['n']} labelled queries over the HO-3 policy corpus; a query counts only if "
        f"every relevant clause is in the top {report['k']}",
        f"- **Recall@{report['k']}: {report['recall']:.1%}** (target ≥{TARGET:.0%}); "
        f"{report['hits']} of {report['n']} queries",
        "",
        "## Misses",
        "",
    ]
    if not report["misses"]:
        lines.append("None.")
    else:
        lines += ["| Query | Relevant | Top results |", "|---|---|---|"]
        lines += [
            f"| {m['query']} | {', '.join(m['relevant'])} | {', '.join(m['top'])} |"
            for m in report["misses"]
        ]
    return "\n".join(lines) + "\n"


def main() -> None:
    from claims_core.adapters.embedders import CassetteEmbedder, GeminiEmbedder
    from claims_core.retrieval import PolicyIndex
    from claims_core.settings import CoreSettings

    parser = argparse.ArgumentParser(description="Retrieval recall@k over labelled queries")
    parser.add_argument("--mode", choices=["record", "replay"], default="replay")
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--queries", type=Path, default=Path("evals/data/policy_queries.jsonl"))
    parser.add_argument(
        "--cassette-dir", type=Path, default=Path("evals/cassettes/embeddings/gemini-embedding-2")
    )
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    args = parser.parse_args()

    if args.mode == "record":
        key = CoreSettings().google_api_key
        if not key:
            raise SystemExit("GOOGLE_API_KEY is not set (needed for --mode record)")
        embedder = CassetteEmbedder(args.cassette_dir, "record", GeminiEmbedder.from_api_key(key))
    else:
        embedder = CassetteEmbedder(args.cassette_dir, "replay", model="gemini-embedding-2")
    index = PolicyIndex.load(embedder)
    queries = [json.loads(x) for x in args.queries.read_text().splitlines() if x.strip()]
    results = {
        q["query"]: [h.clause_id for h in index.search(q["query"], k=args.k)] for q in queries
    }
    report = recall_at_k(results, queries, args.k)
    args.reports_root.mkdir(parents=True, exist_ok=True)
    (args.reports_root / "phase3-retrieval.json").write_text(json.dumps(report, indent=2))
    (args.reports_root / "phase3-retrieval.md").write_text(to_markdown(report))
    print(to_markdown(report))
