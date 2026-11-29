# ADR 0009: Commit the evaluation dataset

- **Status:** Accepted
- **Spec decision:** Phase 4 spec §6 (supports the CI eval gate); amends ADR 0004

## Context
The extraction cassettes are keyed by the exact bytes of each document. The PDF templates name
fonts they do not embed, so the rendered bytes depend on each platform's fallback font: Linux
renders DejaVu Serif and macOS Times New Roman. A dataset built in CI (Linux) therefore does not
match the cassettes recorded on macOS. This already broke replay once, when Phase 2a's
`make reset` let the Compose seed rebuild `data/synth/v2` inside a Linux container.

## Options considered
1. Commit `data/synth/v2` and have CI replay those exact bytes.
2. Bundle a font in the templates and re-record every extraction call. Cleaner, but pango and
   HarfBuzz versions still differ between macOS and Ubuntu and may change the bytes anyway.
3. Build the dataset and record cassettes inside the Linux image, and run local evals in Docker
   too. Consistent, but a full re-record and a slower local loop.

## Decision
Option 1. `data/synth/v2` (about 30 MB, 889 files) is committed; the rest of `data/` stays
ignored. CI never runs `make synth`; it replays the committed dataset against the committed
cassettes. The Python image also bakes the dataset in for the seed job.

## Consequences
- A one-off 30 MB in git. Any dataset change is a reviewed diff.
- `make synth` on another platform produces different PDFs; the committed copy is the reference.
- Bundling a font (option 2) remains the fix if the dataset ever has to be regenerated.
