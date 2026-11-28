import json

import pytest

from claims_core.adapters.embedders import FakeEmbedder
from claims_core.reference import load_clauses
from claims_core.retrieval import INDEX_PATH, PolicyIndex


def test_query_equal_to_a_clause_text_ranks_it_first():
    clauses = load_clauses()
    index = PolicyIndex.build(clauses, FakeEmbedder())
    target = next(c for c in clauses if c.clause_id == "SEC1-EXCL-SEEPAGE")
    hits = index.search(f"{target.title}\n{target.text}", k=3)
    assert len(hits) == 3 and hits[0].clause_id == "SEC1-EXCL-SEEPAGE"
    assert hits[0].score == pytest.approx(1.0)
    assert hits[0].score >= hits[1].score >= hits[2].score


def test_load_round_trips_and_validates(tmp_path):
    clauses, embedder = load_clauses(), FakeEmbedder()
    path = tmp_path / "index.json"
    path.write_text(json.dumps(PolicyIndex.build(clauses, embedder).to_json()))
    assert PolicyIndex.load(embedder, path).search("theft", k=1)

    class Other(FakeEmbedder):
        model = "other-model"

    with pytest.raises(ValueError, match="built with fake-embedding"):
        PolicyIndex.load(Other(), path)
    data = json.loads(path.read_text())
    data["vectors"].pop("SEC1-COV-A")
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="SEC1-COV-A"):
        PolicyIndex.load(embedder, path)


def test_committed_index_covers_the_corpus():
    data = json.loads(INDEX_PATH.read_text())
    assert data["model"] == "gemini-embedding-2" and data["dims"] == 768
    assert set(data["vectors"]) == {c.clause_id for c in load_clauses()}
