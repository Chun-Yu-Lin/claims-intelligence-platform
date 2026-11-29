# Phase 5: Business Case and Docs

- **Status:** Implemented
- **Builds on:** [`claims-platform-domain-architecture-design.md`](claims-platform-domain-architecture-design.md) (the domain spec) and Phases 0–4.
- **Scope:** a lean version of domain-spec Phase 5 (modules 7 and 8):
  - a voter-set experiment replayed from the recorded calls;
  - a cost model and value summary generated from the committed reports and a business-inputs file;
  - C4 diagrams in Mermaid;
  - a README results table;
  - an executive walkthrough published as a single static page on GitHub Pages.
- **No new paid model calls.**

---

## 1. Goals

1. Show what each extraction voter adds: accuracy, trust and cost for every voter set, so the 3-way vote is justified by data or replaced by a cheaper set.
2. Tie the system to money, with every input traced to a committed report or the business-inputs file.
3. Make the work understandable without reading the code: architecture diagrams, a results table with evidence links, and a short executive walkthrough page whose numbers come straight from the reports.

**Non-goals:**
- per-field model routing (sending different fields to different models);
- a technical walkthrough or a tutorial;
- Structurizr, a static-site generator, or any front-end build step;
- re-recording or new live calls.

## 2. Voter-set experiment

- **Command:** `uv run eval-routing` (module `claims_evals.routing`), added to `make eval-reports`.
- **Method:** re-vote the stored test-split votes (`fields.jsonl`, as the calibration eval already does) for each voter set:
  - each model alone (`gemini-3.6-flash`, `claude-haiku-5-5`, `gpt-6-luna`);
  - each pair;
  - all three.

  That's 7 sets. Agreement is computed against the set's size, as in production. Cost and latency come from a new `runs.jsonl` that the extraction eval writes next to `fields.jsonl`, with one row per document run. Nothing is replayed.
- **Metrics per set:**
  - clean and messy critical-field accuracy;
  - **gate pass share:** the share of critical fields at full agreement, a proxy for how much can flow without review;
  - **wrong at full agreement:** the count and share of critical fields that are wrong yet fully agreed, which is the risk the gate can't catch. A lone model always agrees with itself, so for a single model this equals its error count;
  - ECE (agreement as confidence);
  - extraction cost and summed call latency per claim.
- **Frontier:** a set is on the cost–risk frontier when no other set is both cheaper and has fewer wrong-at-full-agreement fields. The report marks it.
- **Outputs:** `evals/reports/phase5-voter-sets.json` and `.md`, with one table sorted by cost.
- **ADR 0010: voter-set choice.** Records the decision the numbers support: keep all three, or move to a cheaper set. A change to the production default would be a separate follow-up, not part of this phase.

## 3. Cost model and value summary

- **Command:** `uv run eval-business-case` (module `claims_evals.business_case`), added to `make eval-reports` after the reports it reads.
- **Business inputs:** `evals/business_case.yaml`. Each value has a one-line `note` explaining it. Defaults:

  | Key | Default | Meaning |
  |---|---|---|
  | `claims_per_year` | 50,000 | water-damage claims handled per year, surge included |
  | `manual_minutes_per_claim` | 45 | intake and triage done fully by hand |
  | `assisted_minutes_per_claim` | 15 | review of a claim routed to a person, with extracted facts and cited clauses |
  | `auto_route_minutes_per_claim` | 3 | spot check of an auto-routed claim |
  | `adjuster_cost_per_hour_usd` | 60 | loaded cost |
  | `platform_cost_per_month_usd` | 1,500 | GKE Autopilot, Cloud SQL and storage, estimated from list prices |
  | `build_cost_usd` | 150,000 | one-off implementation and rollout |

- **Measured inputs**, read from committed report JSONs:
  - extraction cost per claim (`phase2b-extraction-test`);
  - agent cost per review (`phase3-agent-test`);
  - auto-route share and wrong auto-routes (`phase2b-agent-test`);
  - critical-field accuracy (`phase2b-extraction-test`).
- **Calculation (per year):**
  - **manual cost** = claims × manual minutes ÷ 60 × hourly cost;
  - **model cost** = claims × (extraction + agent cost per claim);
  - **platform cost** = monthly platform cost × 12;
  - **reviewer cost** = claims × (auto-route share × auto-route minutes + (1 − auto-route share) × assisted minutes) ÷ 60 × hourly cost;
  - **net saving** = manual cost − (model + platform + reviewer cost);
  - **adjuster hours saved** and **cost per claim** (manual against automated, split into tokens, platform and reviewer time);
  - **payback months** = build cost ÷ (net saving ÷ 12).
- **Sensitivity:** net saving and payback recomputed with the auto-route share at the measured value, at the dataset ceiling (34%) and at the 50% target, and with assisted minutes at 10 and 20.
- **Outputs:** `evals/reports/phase5-business-case.json` and `.md`. Each measured input carries its source report and key.
- **In sync:** the eval gate already regenerates all reports and fails on `git diff`, so a changed input or report that isn't recommitted fails CI. No new gate targets.

## 4. Docs

- **`docs/architecture.md`:** C4 views as Mermaid flowcharts, which GitHub renders (its Mermaid C4 syntax is still experimental):
  - **context:** policyholder documents, adjuster, the platform, and model providers;
  - **containers:** gateway (API + MCP), trust worker, agent service, review UI, Postgres, object store;
  - **deployment:** kind and GKE Autopilot with Cloud SQL, GCS and Vertex AI.

  Each view has a short paragraph linking to the relevant ADRs.
- **README:** a results table near the top: extraction accuracy (clean / messy), ECE, recall@5, citation accuracy, auto-route share, wrong auto-routes, cost per claim, net annual saving. Each row links to its report. Links to `docs/architecture.md` and the walkthrough.
- **Executive walkthrough page (`docs/site/`):** see section 5.

## 5. Executive walkthrough page

- **Job:** a public one-pager. It shows the problem, the solution (idea and a simple architecture), the impact (evidence and value) and the risk controls.
- **Form:** one static `docs/site/index.html` with inline CSS and a small inline script. No framework and no build step. Archivo comes from Google Fonts.
- **Title:** an action title stating the impact (triage cost cut and adjuster hours freed), with a subtitle carrying the rest: accuracy, straight-through share, wrong closures and net saving.
- **Hero:** the claim's path as one line of steps, from documents in through extraction, checks and agent review to a fork marked with the measured split: closed straight through or sent to an adjuster.
- **Five sections numbered like clauses**, with a sticky § rail on the left:
  - §1 the problem;
  - §2 the solution, with a three-tier architecture diagram (people, platform, models and data);
  - §3 the evidence table;
  - §4 the value ledger;
  - §5 risk controls as an "always / never" block.
- **Measured figures** have a highlighter mark and link to their report.
- **Tokens:**
  - **Palette:** frost paper `#EEF2F1` (background), policy ink `#1C2628` (text), carbon-copy cobalt `#2B45C8` (links, rules, lines), highlighter `#F2E35E` (measured numbers), slate `#5D6B6E` (secondary text).
  - **Type:** Archivo throughout. The expanded width is for headings and clause numbers; tabular figures for numbers.
- **Numbers:** `make eval-reports` writes `docs/site/numbers.json` (each figure with its display text, kind and source) from the voter-set, business-case and Phase 2b/3 reports.
  - The page reads every figure from it, so the page can't drift from the reports, and the eval gate's `git diff` check covers the file.
  - Without the JSON (for example when opened as a file), the page shows a short message on how to serve it locally.
- **Quality floor:**
  - responsive to phone width;
  - visible keyboard focus;
  - `prefers-reduced-motion` respected; the only motion is a single draw of the hero line on load;
  - WCAG AA contrast.
- **Publishing:** `.github/workflows/pages.yml` deploys `docs/site` with `actions/upload-pages-artifact` and `actions/deploy-pages`, on pushes to main that touch `docs/site/**`, plus a manual trigger. The repo's Pages source must be set to GitHub Actions once. The README links to the published URL.

## 6. Testing

- **Voter sets:**
  - subset generation (7 sets, stable order);
  - frontier marking on fixture rows;
  - wrong-at-full-agreement counting, including the single-model case.
- **Business case:**
  - the calculation on a fixture assumptions dict and fixture report values, with hand-checked numbers;
  - every output line has a source;
  - a missing report or assumption key fails with a clear error.
- **Reports:** `make eval-reports` regenerates both new reports and `docs/site/numbers.json` offline, and `make eval-gate` passes.
- **Page:** a test checks that every figure key the page references exists in `numbers.json`. A browser review with screenshots at desktop and phone width.

## 7. Decisions (ADRs)

- **ADR 0010: voter-set choice**, based on the experiment in section 2.

## 8. Done when

1. `make eval-reports` writes `phase5-voter-sets` and `phase5-business-case`, and `make eval-gate` passes in CI.
2. Every measured value-summary input names its source report.
3. `docs/architecture.md` and the README results table are written, and every README number links to evidence.
4. The walkthrough page is live on GitHub Pages, reads all its figures from `numbers.json`, and passes the browser review at desktop and phone width.
5. ADR 0010 is written, and the domain spec's Phase 5 row is updated.
6. `make lint && make test` pass.

## 9. Departures from the spec

- The voter-set report is written per split (`phase5-voter-sets-dev` and `-test`), so the ADR 0010 decision is read on dev and confirmed on test.
- The eval gate also fails on untracked files under `evals/reports` and `docs/site`.
