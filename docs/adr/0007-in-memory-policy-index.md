# ADR 0007: Search the policy with committed embeddings and in-memory cosine

- **Status:** Accepted
- **Spec decision:** Phase 3 spec §3 (how the agent finds policy wording)

## Context
Up to Phase 2b the agent received all 8 water clauses through `get_policy_clauses`, and its
prompt named the clause for every peril. Its citations showed the prompt was followed, not that
the policy was read. Phase 3 gives the agent a ~40-clause HO-3 policy and a search tool, and takes
the clause rules out of the prompt.

## Options considered
1. Embedding vectors built once, committed with the corpus, and ranked by cosine in memory.
2. pgvector in the existing Postgres: closer to production, but a new image and a migration.
3. A managed vector service: real scaling, but new infrastructure and cost for 40 clauses.
4. Hybrid BM25 + embeddings: better on exact terms, but two retrievers to build and tune.

## Decision
Option 1. `uv run build-policy-index` embeds each clause (title and text) with
`gemini-embedding-2` at 768 dimensions and commits the vectors. The gateway loads them into a
NumPy matrix and serves `search_policy` over MCP; a query costs one embedding call.
- One text per embedding call: `gemini-embedding-2` merges several inputs into a single vector,
  and it ignores `task_type`, so there is no separate query or document mode.
- Loading fails loudly if the index was built with another model or does not cover exactly the
  corpus clause IDs.
- The agent's tool list drops `get_policy_clauses` (the UI and reviewers keep it), so it can only
  cite what search returned.

## Consequences
- No new infrastructure; the retrieval eval replays query embeddings from cassettes for free.
- Any clause change needs `uv run build-policy-index`, or the gateway refuses to start.
- In-memory cosine is fine up to a few thousand clauses; beyond that, option 2 or 3.
- Each review now makes several searches: the agent costs about $0.04 per review instead of
  $0.02.
- Recall@5 is 100% on 20 labelled queries, and citation accuracy 98% on the held-out test split.
