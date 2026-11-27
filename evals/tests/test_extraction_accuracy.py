from claims_evals.extraction_accuracy import score_claim, summarise, to_markdown
from synthdata.sampler import generate_claims


def perfect_extraction(truth):
    out = {}
    for prefix, model in (
        ("fnol", truth.fnol),
        ("declarations", truth.declarations),
        ("plumber_invoice", truth.plumber_invoice),
    ):
        for name, value in model.model_dump(mode="json").items():
            out[f"{prefix}.{name}"] = value
    return out


def test_perfect_extraction_scores_100_percent_with_cosmetic_differences():
    truth = generate_claims(1, seed=2)[0]
    extracted = perfect_extraction(truth)
    extracted["fnol.policy_number"] = f" {truth.fnol.policy_number.lower()} "
    scores = score_claim(truth, extracted)
    assert len(scores) == 12 and all(scores.values())


def test_wrong_and_missing_fields_are_counted():
    truth = generate_claims(1, seed=2)[0]
    extracted = perfect_extraction(truth)
    extracted["plumber_invoice.total_amount"] = 1.0
    del extracted["fnol.date_of_loss"]
    scores = score_claim(truth, extracted)
    assert not scores["plumber_invoice.total_amount"] and not scores["fnol.date_of_loss"]

    report = summarise([scores, score_claim(truth, perfect_extraction(truth))])
    assert report.n_claims == 2
    assert report.overall == 22 / 24
    assert report.per_field["plumber_invoice.total_amount"] == 0.5
    assert "| plumber_invoice.total_amount | 50.0% |" in to_markdown(report)
