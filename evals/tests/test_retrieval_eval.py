from claims_evals.retrieval import recall_at_k, to_markdown

QUERIES = [
    {"query": "a", "relevant": ["X"]},
    {"query": "b", "relevant": ["Y", "Z"]},
]


def test_recall_requires_every_relevant_clause_in_top_k():
    results = {"a": ["X", "Q"], "b": ["Y", "Q", "R"]}
    rep = recall_at_k(results, QUERIES, k=3)
    assert (rep["n"], rep["hits"], rep["recall"]) == (2, 1, 0.5)
    assert rep["misses"] == [{"query": "b", "relevant": ["Y", "Z"], "top": ["Y", "Q", "R"]}]
    md = to_markdown(rep)
    assert "Recall@3" in md and "| b |" in md


def test_no_misses_says_so():
    rep = recall_at_k({"a": ["X"]}, QUERIES[:1], k=5)
    assert rep["recall"] == 1.0 and "None." in to_markdown(rep)
