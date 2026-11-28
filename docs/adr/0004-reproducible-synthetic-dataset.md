# ADR 0004: Reproducible synthetic dataset; commit only the non-deterministic inputs

- **Status:** Accepted
- **Spec decision:** Phase 2a spec §8 (builds on D5, truth-first synthetic data)

## Context
Phase 2a's dataset has 100 claims, each with six rendered documents, 1-3 photos, LLM-written
narratives and seeded mess (scans, format variation, missing fields). The extraction eval
replays recorded model calls keyed by the SHA-256 of each document, so a recording is only
reusable if regenerating the dataset produces byte-identical files.

## Options considered
1. Commit the whole dataset: always identical, but tens of MB of PDFs in git, and every
   generator change is a large binary diff.
2. Regenerate everything each time, including narratives and photos: nothing to commit, but
   LLM text and generated images differ on every run, so cassettes never match.
3. Make rendering and transforms deterministic, and commit only the inputs a model produces
   (narratives.jsonl and the ~48-image photo library, a few MB).

## Decision
Option 3. Rendering uses fixed PDF metadata; scans use a per-document seed and fixed dates;
narratives and photos are read from committed files. A test rebuilds packets and compares hashes.

## Consequences
- `make synth` rebuilds `data/synth/v2` offline, and recorded eval runs keep replaying for free.
- Byte-identical holds for the same platform and library versions (`uv.lock` pins the Python
  side). Fonts and libjpeg differ between macOS and Linux, so a dataset built in CI will not match
  cassettes recorded on a laptop. Phase 7's CI eval gate must build the dataset and record on
  the same platform, or publish the dataset as an artifact.
- Deterministic PDFs need WeasyPrint to subset fonts with HarfBuzz (`libharfbuzz-subset0` on
  Debian/Ubuntu; included with Homebrew's pango). Without it WeasyPrint falls back to fontTools,
  which stamps the current time into every embedded font, so no two renders match.
- Narratives are tied to the truth by a spec hash: changing the sampler makes the committed
  narratives stale, and generation fails loudly until `synth-narratives` is rerun.
