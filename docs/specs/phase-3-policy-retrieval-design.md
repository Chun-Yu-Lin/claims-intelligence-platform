# Phase 3: Policy Retrieval

- **Status:** Implemented
- **Builds on:** [`claims-platform-domain-architecture-design.md`](claims-platform-domain-architecture-design.md) (the domain spec) and [`phase-2b-trust-measurement-design.md`](phase-2b-trust-measurement-design.md).
- **Scope:** a lean version of domain-spec Phase 3. The agent finds the policy wording it needs by search and cites what it found, instead of reading coverage rules and clause IDs from its prompt.

## Why

Today the agent receives all 8 water clauses through `get_policy_clauses`, and its prompt spells out every peril-to-clause rule ("gradual_seepage ≥ 14 days → NOT_COVERED, cite SEC1-EXCL-SEEPAGE"). The citations show the prompt was followed, not that the policy was read. This phase gives the agent a real policy to search and takes the answers out of the prompt.

---

## 1. Goals

1. A synthetic HO-3 policy corpus of about 40 clauses, with near-miss distractors.
2. Semantic search over it, exposed to the agent as an MCP tool.
3. An agent prompt (`agent-v4`) with the procedure only: no clause IDs and no coverage rules.
4. Two measurements: retrieval recall@5 and agent citation accuracy.

**Non-goals:**
- the coverage specialist over A2A and reconciliation;
- hybrid (keyword + vector) search, and chunking a long policy document;
- groundedness and refusal evals;
- a vector database (pgvector or a managed service);
- the PDF font fix from Phase 2b.

## 2. Corpus

`packages/claims_core/src/claims_core/reference/ho3_policy.json` replaces `ho3_water_clauses.json`. Each clause has `clause_id`, `section`, `title` and `text`.

- **The 8 current clauses stay word for word**, so every gold citation and every recorded recommendation stays valid.
- About 32 more clauses complete a plausible HO-3 form:
  - **Section I perils:** fire or lightning, windstorm or hail, explosion, theft, falling objects, weight of ice, snow or sleet, collapse.
  - **Section I exclusions:** mold, fungus or wet rot; earth movement; neglect; ordinance or law; power failure; intentional loss.
  - **Section I conditions:** duties after loss, reasonable repairs (mitigation), deductible, loss settlement, appraisal, other insurance.
  - **Definitions** and the endorsement schedule.
- Several distractors deliberately sit near water claims (mold, weight of ice, reasonable repairs, collapse), so search has to tell them apart.
- The corpus is written by hand in this phase and reviewed as plain JSON. No model generates it.
- `PolicyClause` gains `section`. `load_clauses()` keeps its name and now returns the full corpus.

## 3. Search

- **`Embedder` port** (`claims_core.ports`): `embed(texts: list[str], *, task: Literal["document", "query"]) -> list[list[float]]`, with adapters:
  - `GeminiEmbedder` (`gemini-embedding-2`);
  - `FakeEmbedder` (deterministic hash vectors, for tests);
  - `CassetteEmbedder` (record and replay, keyed by model, task and text, the same way as LLM cassettes).
- **The index is built once and committed.** `uv run build-policy-index` embeds every clause as a document and writes `reference/ho3_policy_index.json` (model, dimension, one vector per clause ID). Loading checks that the index covers exactly the corpus clause IDs, and fails loudly if not.
- **`PolicyIndex.search(query, k=5)`** embeds the query and ranks clauses by cosine similarity in memory (NumPy), returning clause ID, title, text and score.
- **Gateway:**
  - new MCP tool `search_policy(query: str, k: int = 5)` for the `core_agent` role;
  - `get_policy_clauses` is removed from the agent's tool list. The REST endpoint stays and returns the full corpus for the UI;
  - `record_recommendation` still rejects cited clause IDs that aren't in the corpus;
  - the gateway uses the live Gemini embedder. Its key reaches the gateway through `.env` in Compose.

## 4. Agent (`agent-v4`)

The instruction keeps only the procedure:

1. Call `get_claim`.
2. Search the policy for what decides coverage: the cause of loss, any endorsement in the declarations, and whether the loss date is inside the policy period. Several searches are expected.
3. Decide `coverage_position` from the wording retrieved. Use NEEDS_INFO when the facts or the wording don't settle it.
4. Cite only clause IDs that search returned and that support the position.
5. Route:
   - SIU if `rule.estimate_supported` is flagged;
   - FAST_TRACK only if COVERED, the claimed amount is at most 10,000 USD, no rule check is flagged and the key facts are certain;
   - otherwise FIELD if an inspection is needed, else DESK.
6. Call `record_recommendation` once.

Routing rules stay because they're business procedure, not policy wording. The tool filter becomes `get_claim`, `search_policy` and `record_recommendation`. The data-not-instructions sentence stays.

## 5. Evals

### 5.1 Retrieval recall@5 (`evals/src/claims_evals/retrieval.py`)

- `evals/data/policy_queries.jsonl` holds about 20 queries, phrased the way the agent would search, each with its relevant clause IDs. For example:
  - "pipe burst from freezing" → `SEC1-PERIL-ACCIDENTAL-DISCHARGE`, `SEC1-FREEZING-CONDITION`;
  - "slow leak under the sink for months" → `SEC1-EXCL-SEEPAGE`;
  - "sewer backed up into the basement" → `END-WATER-BACKUP`, `SEC1-EXCL-WATER`.
- **Metric:** the share of queries whose relevant clauses all appear in the top 5. **Target ≥90%.**
- Query embeddings come from committed cassettes, so the report replays free.
- The report lists every miss with its top-5 results.

### 5.2 Citation accuracy (in `evals/src/claims_evals/agent.py`)

- `AgentRow` gains `gold_clauses`.
- **Citation accuracy:** the share of reviews whose cited clauses include **all** of the claim's `gold_clauses` (from the truth labels). **Target ≥90%.**
- **Extra citations:** the share of reviews citing a clause outside `gold_clauses`. Reported for information only, because a thorough answer may cite a related condition.
- The existing agent metrics stay: route and coverage accuracy on the accepted set, auto-route share and wrong auto-routes. They must not get worse now that coverage comes from search.

### 5.3 Runs

- **Dev:** one agent run per claim, repeated while iterating on the `agent-v4` prompt.
- **Test:** one run, **once**, at the end. Its numbers go in the README.
- Results go to `evals/results/agent/<split>/agent-v4/`, next to the `agent-v3` results, which stay as the baseline.

## 6. Testing

- **Corpus:** unique clause IDs; the 8 original clauses unchanged, byte for byte; every clause has a non-empty section, title and text.
- **Index:** it covers exactly the corpus IDs; a mismatch raises.
- **Search:** with `FakeEmbedder`, a query identical to a clause's text ranks that clause first; `k` is respected.
- **Embedder cassette:** record then replay gives identical vectors; a replay miss raises.
- **Gateway:** `search_policy` is served over MCP to `core_agent` and not to `reviewer`.
- **Agent:** the instruction contains none of the corpus clause IDs; the tool filter is exactly the three tools.
- **Eval scoring:** recall@5 and citation accuracy on hand-built fixtures.

## 7. Done when

1. Recall@5 and citation accuracy are reported on test against the 90% targets, with any miss written up as a finding.
2. Route and coverage accuracy and wrong auto-routes on test are reported next to the `agent-v3` baseline.
3. `make eval-reports` regenerates every report offline.
4. `make up` runs end to end with `search_policy`, and no claim is left in `CHECKED`.
5. `make lint && make test && make ui-test` pass, and CI is green.
6. The domain spec's Phase 3 row is updated to the lean scope, and ADR 0007 records the in-memory embedding index choice.
