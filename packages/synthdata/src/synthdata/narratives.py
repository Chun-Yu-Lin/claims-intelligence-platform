"""Free text written by an LLM from the truth, guarded so it never drops or contradicts a fact.

Narratives are generated once (synth-narratives, needs an API key) and committed. Dataset builds
read the committed file, so documents are reproducible. Tests use template text instead.
"""

import argparse
import hashlib
import json
import re
from collections.abc import Mapping
from importlib.resources import files
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from claims_core.ports import LLMClient, LLMRequest
from synthdata.formats import DATE_STYLES, format_date
from synthdata.truth import TruthClaim

SLOTS = ("plumber_invoice", "mitigation_invoice", "repair_estimate", "adjuster_notes")
DEFAULT_NARRATIVES = Path(str(files("synthdata").joinpath("assets/narratives.jsonl")))
NARRATIVE_SCHEMA = {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
}
DAY_COUNT = re.compile(r"\b(\d+)[\s-]*days?\b")
MAX_CHARS = 1200

CAUSE_WORDS: dict[str, tuple[str, ...]] = {
    "sudden_discharge": ("burst", "split", "ruptured"),
    "gradual_seepage": ("seep", "slow leak", "gradual"),
    "external_flood": ("flood", "surface water", "runoff"),
    "sewer_backup": ("backup", "back-up", "backed up", "sewer"),
    "wear_and_tear": ("wear", "deteriorat", "corroded", "worn"),
}
FORBIDDEN: dict[str, tuple[str, ...]] = {
    "sudden_discharge": ("seepage", "flood", "sewer"),
    "gradual_seepage": ("burst", "flood", "sewer"),
    "external_flood": ("burst", "seepage", "sewer"),
    "sewer_backup": ("burst", "seepage"),
    "wear_and_tear": ("burst", "flood", "sewer"),
}
STORY: dict[str, str] = {
    "sudden_discharge": "a water supply pipe burst suddenly when it froze during the hard freeze",
    "gradual_seepage": "a slow leak seeped water for weeks before anyone noticed",
    "external_flood": "surface water from snowmelt runoff came in from outside; plumbing was fine",
    "sewer_backup": "sewage backed up through a floor drain from the municipal sewer line",
    "wear_and_tear": "an old, corroded fitting finally failed from age and wear",
}
NO_LEAK = ("no plumbing failure", "no plumbing leak", "no leak")
SAME_DAY = ("same day", "same-day", "less than a day", "within hours")


class NarrativeRejected(RuntimeError):
    pass


class StaleNarratives(RuntimeError):
    pass


class NarrativeSpec(BaseModel):
    model_config = ConfigDict(frozen=True)

    slot: str
    brief: str
    facts: tuple[str, ...]
    required: tuple[tuple[str, ...], ...]  # each group: at least one phrase must appear
    forbidden: tuple[str, ...] = ()
    leak_days: int | None = None  # every "<n> day(s)" mention must equal this
    forbid_day_counts: bool = False  # no "<n> day(s)" mention at all

    @property
    def hash(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:16]


def narrative_specs(t: TruthClaim) -> dict[str, NarrativeSpec]:
    cause = t.plumber_invoice.cause_category
    words, forbidden = CAUSE_WORDS[cause], FORBIDDEN[cause]
    room = t.fnol.affected_rooms[0]
    days = t.plumber_invoice.leak_duration_days
    story = STORY[cause]

    if days is None:
        duration, leak_days, no_counts = NO_LEAK, None, True
    elif days == 0:
        duration, leak_days, no_counts = SAME_DAY, None, True
    else:
        duration, leak_days, no_counts = ((f"{days} day" + ("s" if days > 1 else "")),), days, False

    inspection = t.adjuster_notes.inspection_date
    standing = t.adjuster_notes.standing_water_observed
    water = ("standing water",) if standing else ("no standing water",)
    notes_forbidden = forbidden + (("no standing water",) if standing else ())
    rooms = ", ".join(t.fnol.affected_rooms)

    return {
        "plumber_invoice": NarrativeSpec(
            slot="plumber_invoice",
            brief="the 'work performed' paragraph of a licensed plumber's invoice",
            facts=(
                f"What happened: {story}.",
                f"Room: {room}.",
                "Leak duration: "
                + (
                    "no leak - no plumbing failure was found"
                    if days is None
                    else "less than a day"
                    if days == 0
                    else f"{days} days"
                ),
            ),
            required=(words, (room,), duration),
            forbidden=forbidden,
            leak_days=leak_days,
            forbid_day_counts=no_counts,
        ),
        "mitigation_invoice": NarrativeSpec(
            slot="mitigation_invoice",
            brief="the 'cause of loss' note on a water-mitigation company's invoice",
            facts=(f"What happened: {story}.", f"Room: {room}."),
            required=(words, (room,)),
            forbidden=forbidden,
        ),
        "repair_estimate": NarrativeSpec(
            slot="repair_estimate",
            brief="the 'scope of work' paragraph of a contractor's repair estimate",
            facts=(
                f"Rooms to repair: {rooms}.",
                "Work: remove wet drywall, repaint, replace baseboards and flooring.",
            ),
            required=((room,),),
            forbidden=forbidden,
        ),
        "adjuster_notes": NarrativeSpec(
            slot="adjuster_notes",
            brief="an insurance field adjuster's inspection notes",
            facts=(
                f"What happened: {story}.",
                f"Rooms: {rooms}.",
                f"Inspection date: {inspection.isoformat()}.",
                "Standing water at inspection: " + ("yes" if standing else "no"),
            ),
            required=(words, tuple(format_date(inspection, s) for s in DATE_STYLES), water),
            forbidden=notes_forbidden,
        ),
    }


def check_narrative(spec: NarrativeSpec, text: str) -> list[str]:
    low = text.lower()
    problems = [
        f"must include one of: {' | '.join(alts)}"
        for alts in spec.required
        if not any(a.lower() in low for a in alts)
    ]
    problems += [f"must not use '{w}'" for w in spec.forbidden if w.lower() in low]
    counts = [int(m) for m in DAY_COUNT.findall(low)]
    if spec.leak_days is not None:
        problems += [
            f"says {c} days; the duration is {spec.leak_days}"
            for c in counts
            if c != spec.leak_days
        ]
    elif spec.forbid_day_counts and counts:
        problems.append(f"must not mention a number of days (found {counts})")
    if len(text) > MAX_CHARS:
        problems.append(f"too long ({len(text)} > {MAX_CHARS} characters)")
    return problems


def template_narrative(spec: NarrativeSpec) -> str:
    """Deterministic text that satisfies the guard (tests and offline builds)."""
    return "Notes: " + "; ".join(alts[0] for alts in spec.required) + "."


def _prompt(spec: NarrativeSpec, feedback: list[str]) -> str:
    lines = [
        f"Write {spec.brief} for a US homeowners water-damage claim.",
        "Facts (use them exactly; do not invent other numbers of days):",
        *[f"- {f}" for f in spec.facts],
        "Include, word for word, at least one phrase from each group:",
        *[f"- {' | '.join(alts)}" for alts in spec.required],
    ]
    if spec.forbidden:
        lines.append(f"Never use these words: {', '.join(spec.forbidden)}.")
    lines.append('2-5 sentences of plain text, no headings. Return JSON: {"text": "..."}.')
    if feedback:
        lines.append("Your previous attempt was rejected: " + "; ".join(feedback))
    return "\n".join(lines)


def write_narrative(llm: LLMClient, spec: NarrativeSpec, *, model: str, attempts: int = 3) -> str:
    feedback: list[str] = []
    for attempt in range(1, attempts + 1):
        response = llm.generate_json(
            LLMRequest(
                model=model,
                prompt=_prompt(spec, feedback),
                document=b"",
                mime_type="text/plain",
                json_schema=NARRATIVE_SCHEMA,
                temperature=1.0,
                run_index=attempt,
            )
        )
        try:
            text = json.loads(response.text)["text"].strip()
        except (ValueError, KeyError, TypeError, AttributeError):
            feedback = ['the response was not JSON with a "text" field']
            continue
        feedback = check_narrative(spec, text)
        if not feedback:
            return text
    raise NarrativeRejected(f"{spec.slot}: {'; '.join(feedback)}")


def save_narratives(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = sorted(rows, key=lambda r: (r["claim_id"], r["slot"]))
    path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in ordered))


def load_narratives(path: Path) -> dict[tuple[str, str], dict]:
    if not path.exists():
        return {}
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return {(r["claim_id"], r["slot"]): r for r in rows}


def attach_narratives(
    truth: TruthClaim, store: Mapping[tuple[str, str], dict] | None
) -> TruthClaim:
    texts = {}
    for slot, spec in narrative_specs(truth).items():
        if store is None:
            texts[slot] = template_narrative(spec)
            continue
        row = store.get((truth.claim_id, slot))
        if row is None or row["spec_hash"] != spec.hash:
            raise StaleNarratives(
                f"{truth.claim_id}/{slot}: narrative missing or outdated - run synth-narratives"
            )
        texts[slot] = row["text"]
    mitigation = truth.mitigation_invoice.model_copy(
        update={"cause_description": texts["mitigation_invoice"]}
    )
    return truth.model_copy(update={"narratives": texts, "mitigation_invoice": mitigation})


def main() -> None:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    from claims_core.adapters.factory import build_llm_client
    from claims_core.settings import CoreSettings
    from synthdata.sampler import generate_claims

    parser = argparse.ArgumentParser(description="Write fact-guarded narratives (needs a key)")
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out", type=Path, default=DEFAULT_NARRATIVES)
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()

    settings = CoreSettings()
    model = settings.extraction_models[0].model  # narratives are written by the primary model
    llm = build_llm_client(settings, mode="live", models=[model])
    store = load_narratives(args.out)
    todo = [  # resumable: rows already written for the same spec are skipped
        (truth.claim_id, slot, spec)
        for truth in generate_claims(args.n, args.seed)
        for slot, spec in narrative_specs(truth).items()
        if store.get((truth.claim_id, slot), {}).get("spec_hash") != spec.hash
    ]
    print(f"{len(todo)} narrative(s) to write with {args.workers} workers", flush=True)
    failures = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = {
            pool.submit(write_narrative, llm, spec, model=model): (
                cid,
                slot,
                spec,
            )
            for cid, slot, spec in todo
        }
        for done, future in enumerate(as_completed(futures), start=1):
            cid, slot, spec = futures[future]
            try:
                text = future.result()
            except NarrativeRejected as exc:
                failures.append(f"{cid}/{slot}: {exc}")
                continue
            store[(cid, slot)] = {
                "claim_id": cid,
                "slot": slot,
                "spec_hash": spec.hash,
                "text": text,
            }
            save_narratives(args.out, list(store.values()))  # main thread only: no lock needed
            print(f"[{done}/{len(todo)}] {cid}/{slot}", flush=True)
    print(f"wrote {len(todo) - len(failures)} narrative(s) to {args.out}")
    if failures:
        raise SystemExit("guard rejected (rerun to retry):\n" + "\n".join(failures))
