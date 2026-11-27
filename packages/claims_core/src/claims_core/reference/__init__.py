"""Reference data shipped with the code (Phase 3 replaces this with retrieval)."""

import json
from functools import cache
from importlib.resources import files

from pydantic import BaseModel, ConfigDict


class PolicyClause(BaseModel):
    model_config = ConfigDict(frozen=True)

    clause_id: str
    title: str
    text: str


@cache
def _load() -> tuple[PolicyClause, ...]:
    raw = files("claims_core.reference").joinpath("ho3_water_clauses.json").read_text("utf-8")
    return tuple(PolicyClause(**item) for item in json.loads(raw))


def load_clauses() -> list[PolicyClause]:
    return list(_load())
