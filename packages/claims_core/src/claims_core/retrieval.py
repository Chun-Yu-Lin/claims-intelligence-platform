"""Semantic search over the HO-3 policy corpus: committed clause vectors, cosine in memory."""

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

import numpy as np

from claims_core.ports import Embedder
from claims_core.reference import PolicyClause, load_clauses

INDEX_PATH = Path(str(files("claims_core.reference").joinpath("ho3_policy_index.json")))


@dataclass(frozen=True)
class SearchHit:
    clause_id: str
    title: str
    text: str
    score: float


def _unit_rows(matrix: np.ndarray) -> np.ndarray:
    return matrix / np.linalg.norm(matrix, axis=-1, keepdims=True)


class PolicyIndex:
    def __init__(
        self,
        clauses: Sequence[PolicyClause],
        vectors: dict[str, list[float]],
        embedder: Embedder,
    ):
        self._clauses, self._vectors, self._embedder = list(clauses), vectors, embedder
        self._matrix = _unit_rows(np.array([vectors[c.clause_id] for c in self._clauses]))

    @classmethod
    def build(cls, clauses: Sequence[PolicyClause], embedder: Embedder) -> "PolicyIndex":
        vectors = {c.clause_id: embedder.embed(f"{c.title}\n{c.text}") for c in clauses}
        return cls(clauses, vectors, embedder)

    @classmethod
    def load(cls, embedder: Embedder, path: Path = INDEX_PATH) -> "PolicyIndex":
        data = json.loads(path.read_text())
        if data["model"] != embedder.model:
            raise ValueError(f"index built with {data['model']}, queries use {embedder.model}")
        clauses = load_clauses()
        expected = {c.clause_id for c in clauses}
        if set(data["vectors"]) != expected:
            diff = sorted(expected ^ set(data["vectors"]))
            raise ValueError(f"index does not match the corpus: {', '.join(diff)}")
        return cls(clauses, data["vectors"], embedder)

    def search(self, query: str, k: int = 5) -> list[SearchHit]:
        q = _unit_rows(np.array(self._embedder.embed(query)))
        scores = self._matrix @ q  # cosine similarity: rows and query are unit vectors
        top = np.argsort(-scores, kind="stable")[:k]
        return [
            SearchHit(c.clause_id, c.title, c.text, round(float(scores[i]), 4))
            for i in top
            for c in [self._clauses[i]]
        ]

    def to_json(self) -> dict:
        dims = len(next(iter(self._vectors.values())))
        return {
            "model": self._embedder.model,
            "dims": dims,
            "vectors": {k: [round(x, 6) for x in v] for k, v in self._vectors.items()},
        }


def main() -> None:
    from claims_core.adapters.embedders import GeminiEmbedder
    from claims_core.settings import CoreSettings

    parser = argparse.ArgumentParser(description="Embed the policy corpus (needs GOOGLE_API_KEY)")
    parser.add_argument("--out", type=Path, default=INDEX_PATH)
    args = parser.parse_args()
    key = CoreSettings().google_api_key
    if not key:
        raise SystemExit("GOOGLE_API_KEY is not set")
    index = PolicyIndex.build(load_clauses(), GeminiEmbedder.from_api_key(key))
    data = index.to_json()
    args.out.write_text(json.dumps(data) + "\n")
    print(f"wrote {len(data['vectors'])} clause vectors ({data['dims']} dims) to {args.out}")
