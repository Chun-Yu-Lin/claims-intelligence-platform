import hashlib

from claims_core.reference import load_clauses

# sha256 prefixes of the Phase 1 texts: these 8 clauses must never change (gold labels cite them).
ORIGINAL = {
    "SEC1-COV-A": "8a870d05ea5a210a",
    "SEC1-PERIL-ACCIDENTAL-DISCHARGE": "ef03604f48c0ba19",
    "SEC1-FREEZING-CONDITION": "b88fc6e14c851c08",
    "SEC1-EXCL-SEEPAGE": "8e0a4f8c99dace81",
    "SEC1-EXCL-WATER": "34df7fad636e1eae",
    "SEC1-EXCL-WEAR": "aea819eb142e7187",
    "END-WATER-BACKUP": "2889b626527695b5",
    "COND-POLICY-PERIOD": "9a632ff70c6d8b19",
}


def test_corpus_has_unique_complete_clauses():
    clauses = load_clauses()
    ids = [c.clause_id for c in clauses]
    assert len(ids) == len(set(ids))
    assert 36 <= len(clauses) <= 45
    assert all(c.section.strip() and c.title.strip() and c.text.strip() for c in clauses)


def test_original_clauses_are_unchanged():
    by_id = {c.clause_id: c for c in load_clauses()}
    for clause_id, digest in ORIGINAL.items():
        assert hashlib.sha256(by_id[clause_id].text.encode()).hexdigest()[:16] == digest
