"""Reference data shipped with the code: the HO-3 policy corpus searched by the agent."""

import json
from functools import cache
from importlib.resources import files

from pydantic import BaseModel, ConfigDict


class PolicyClause(BaseModel):
    model_config = ConfigDict(frozen=True)

    clause_id: str
    section: str
    title: str
    text: str


@cache
def _load() -> tuple[PolicyClause, ...]:
    raw = files("claims_core.reference").joinpath("ho3_policy.json").read_text("utf-8")
    return tuple(PolicyClause(**item) for item in json.loads(raw))


def load_clauses() -> list[PolicyClause]:
    return list(_load())
