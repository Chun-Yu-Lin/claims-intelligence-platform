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


def majority(values: Sequence[Any]) -> tuple[Any, float]:
    norms = [normalise(v) for v in values]
    counts = Counter(norms)
    best = max(counts.values())
    winner = next(n for n in norms if counts[n] == best)  # earliest wins ties
    representative = values[norms.index(winner)]
    return representative, best / len(values)


def aggregate_document_runs(
    claim_id: str,
    doc_type: DocType,
    runs: Sequence[ExtractionRun],
    *,
    created_by: str,
    key: str | None = None,
) -> list[ExtractedField]:
    """One field per schema field, voted across runs. `key` names photos (photo_1, ...)."""
    run_ids = tuple(r.run_id for r in runs)
    fields = []
    for name in EXTRACTION_SCHEMAS[doc_type].model_fields:
        votes = [r.output.get(name) if r.output is not None else None for r in runs]
        value, agreement = majority(votes)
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
