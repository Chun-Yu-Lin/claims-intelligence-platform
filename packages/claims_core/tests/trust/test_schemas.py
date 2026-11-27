import json

from claims_core.domain.enums import DocType
from claims_core.trust.schemas import (
    ALL_CRITICAL_KEYS,
    CRITICAL_FIELDS,
    EXTRACTION_SCHEMAS,
    PlumberInvoiceExtraction,
    field_key,
)


def test_every_critical_field_exists_on_its_schema():
    for doc_type, names in CRITICAL_FIELDS.items():
        assert set(names) <= set(EXTRACTION_SCHEMAS[doc_type].model_fields)


def test_critical_keys_are_doc_dot_field():
    assert field_key(DocType.PLUMBER_INVOICE, "total_amount") == "plumber_invoice.total_amount"
    assert "fnol.date_of_loss" in ALL_CRITICAL_KEYS
    assert len(ALL_CRITICAL_KEYS) == 12


def test_schemas_have_no_refs_so_gemini_accepts_them():
    for schema in EXTRACTION_SCHEMAS.values():
        text = json.dumps(schema.model_json_schema())
        assert "$ref" not in text and "$defs" not in text


def test_all_fields_optional_so_missing_values_become_null():
    empty = PlumberInvoiceExtraction()
    assert empty.total_amount is None and empty.cause_category is None
