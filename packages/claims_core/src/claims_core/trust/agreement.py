from collections import Counter
from collections.abc import Hashable, Sequence
from typing import Any

from claims_core.domain.enums import DocType
from claims_core.domain.models import ExtractedField, ExtractionRun
from claims_core.trust.schemas import EXTRACTION_SCHEMAS, field_key


def normalise(value: Any) -> Hashable:
    """Canonical form for comparing values: case, spacing, list order and cents don't matter."""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int | float):
        return round(float(value), 2)
    if isinstance(value, str):
        return " ".join(value.split()).casefold()
    if isinstance(value, list | tuple):
        return tuple(sorted((normalise(v) for v in value), key=repr))
    if isinstance(value, dict):
        return tuple(sorted((k, normalise(v)) for k, v in value.items()))
    return repr(value)


def majority(values: Sequence[Any], *, planned: int | None = None) -> tuple[Any, float]:
    """Most common value (the earliest wins ties) and its share of `planned` votes.

    `planned` defaults to len(values). Failed runs are left out of `values` but stay in
    `planned`, so a failed call counts against agreement.
    """
    total = planned if planned is not None else len(values)
    if not values or total == 0:
        return None, 0.0
    norms = [normalise(v) for v in values]
    counts = Counter(norms)
    best = max(counts.values())
    winner = next(n for n in norms if counts[n] == best)
    return values[norms.index(winner)], best / total


def aggregate_document_runs(
    claim_id: str,
    doc_type: DocType,
    runs: Sequence[ExtractionRun],
    *,
    created_by: str,
    key: str | None = None,
    planned: int | None = None,
) -> list[ExtractedField]:
    """One field per schema field, voted across successful runs in plan order.

    `planned` is the number of runs that should have happened (default len(runs)); `key` names
    photos (photo_1, ...).
    """
    ok = [r for r in runs if r.output is not None]
    total = planned if planned is not None else len(runs)
    run_ids = tuple(r.run_id for r in ok)
    fields = []
    for name in EXTRACTION_SCHEMAS[doc_type].model_fields:
        value, agreement = majority([r.output.get(name) for r in ok], planned=total)
        fields.append(
            ExtractedField(
                claim_id=claim_id,
                field_name=field_key(key or doc_type, name),
                value=value,
                agreement=agreement,
                run_ids=run_ids,
                created_by=created_by,
            )
        )
    return fields
