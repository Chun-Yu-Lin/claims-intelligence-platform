import json
from decimal import Decimal
from uuid import uuid4

import pytest

from claims_core.adapters.fake_llm import FakeLLMClient
from claims_core.domain.enums import DocType
from claims_core.domain.models import Document
from claims_core.trust.extractor import (
    ExtractionConfig,
    LLMCallFailed,
    Pricing,
    extract_document,
)
from claims_core.trust.prompts import PROMPT_VERSION

DOC = Document(
    document_id=uuid4(),
    claim_id="CLM-1",
    doc_type=DocType.PLUMBER_INVOICE,
    uri="file:///x",
    sha256="a" * 64,
    page_count=1,
)
CONFIG = ExtractionConfig(
    model="gemini-test",
    temperature=1.0,
    pricing=Pricing(input_usd_per_mtok=0.75, output_usd_per_mtok=3.75),
)
GOOD = json.dumps(
    {
        "invoice_number": "INV-1",
        "total_amount": 1234.5,
        "cause_category": "sudden_discharge",
        "service_date": "2026-02-15",
    }
)


def seq(*outputs):
    items = list(outputs)
    return lambda _req: items.pop(0)


def test_valid_output_becomes_a_run_with_cost_and_versions():
    llm = FakeLLMClient(seq(GOOD))
    run = extract_document(llm, DOC, b"%PDF", run_index=2, config=CONFIG)
    assert run.output["total_amount"] == 1234.5
    assert run.output["service_date"] == "2026-02-15"
    assert run.error is None and run.run_index == 2
    assert run.prompt_version == PROMPT_VERSION and run.model == "gemini-test"
    assert run.cost_usd == Decimal("0.001125")  # 1000 in * 0.75/M + 100 out * 3.75/M
    req = llm.requests[0]
    assert req.mime_type == "application/pdf" and req.run_index == 2
    assert "plumber invoice" in req.prompt.lower()


def test_invalid_output_is_repaired_once():
    llm = FakeLLMClient(seq('{"total_amount": "lots"}', GOOD))
    run = extract_document(llm, DOC, b"%PDF", run_index=1, config=CONFIG)
    assert run.output["invoice_number"] == "INV-1"
    assert len(llm.requests) == 2
    assert "not valid" in llm.requests[1].prompt
    assert run.input_tokens == 2000  # both calls are paid for


def test_still_invalid_after_repair_records_an_error_run():
    llm = FakeLLMClient(seq("not json", "still not json"))
    run = extract_document(llm, DOC, b"%PDF", run_index=1, config=CONFIG)
    assert run.output is None and "invalid" in run.error


def test_llm_exceptions_are_retried_with_backoff():
    sleeps = []
    llm = FakeLLMClient(seq(TimeoutError("slow"), GOOD))
    run = extract_document(llm, DOC, b"%PDF", run_index=1, config=CONFIG, sleep=sleeps.append)
    assert run.output is not None and sleeps == [1.0]


def test_llm_exceptions_exhausting_attempts_raise():
    sleeps = []
    llm = FakeLLMClient(lambda _req: TimeoutError("down"))
    with pytest.raises(LLMCallFailed, match="3 attempts"):
        extract_document(llm, DOC, b"%PDF", run_index=1, config=CONFIG, sleep=sleeps.append)
    assert sleeps == [1.0, 2.0]


def test_photos_are_sent_as_jpeg_and_schemas_are_inlined():
    from claims_core.trust.extractor import mime_type_for

    assert mime_type_for("file:///data/claims/CLM-1/photo_2.jpg") == "image/jpeg"
    assert mime_type_for("file:///data/claims/CLM-1/fnol.pdf") == "application/pdf"
    photo = DOC.model_copy(update={"doc_type": DocType.PHOTO, "uri": "file:///x/photo_1.jpg"})
    good = json.dumps({"room": "kitchen", "damage_type": "water_stain", "standing_water": False})
    llm = FakeLLMClient(seq(good))
    run = extract_document(llm, photo, b"\xff\xd8", run_index=1, config=CONFIG)
    assert run.output["room"] == "kitchen"
    assert llm.requests[0].mime_type == "image/jpeg"
    estimate = DOC.model_copy(update={"doc_type": DocType.REPAIR_ESTIMATE})
    llm = FakeLLMClient(seq(json.dumps({"total_amount": 10.0})))
    extract_document(llm, estimate, b"%PDF", run_index=1, config=CONFIG)
    assert "$defs" not in json.dumps(llm.requests[0].json_schema)
