from claims_core.reference import load_clauses


def test_clauses_load_with_unique_ids():
    clauses = load_clauses()
    ids = [c.clause_id for c in clauses]
    assert len(ids) == len(set(ids))
    assert {
        "SEC1-COV-A",
        "SEC1-PERIL-ACCIDENTAL-DISCHARGE",
        "SEC1-EXCL-SEEPAGE",
        "SEC1-EXCL-WATER",
        "SEC1-EXCL-WEAR",
        "END-WATER-BACKUP",
        "COND-POLICY-PERIOD",
    } <= set(ids)
    assert all(c.text.strip() for c in clauses)
