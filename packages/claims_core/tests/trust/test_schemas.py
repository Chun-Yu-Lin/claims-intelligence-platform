import json

from claims_core.domain.enums import DocType
from claims_core.trust.schemas import (
    ALL_CRITICAL_KEYS,
    CRITICAL_FIELDS,
    EXTRACTION_SCHEMAS,
    GATE_CRITICAL_KEYS,
    ROOM_NAMES,
    PhotoObservation,
    PlumberInvoiceExtraction,
    RepairEstimateExtraction,
    doc_key,
    field_key,
    json_schema,
)


def test_every_doc_type_has_a_schema():
    assert set(EXTRACTION_SCHEMAS) == set(DocType)


def test_every_critical_field_exists_on_its_schema():
    for doc_type, names in CRITICAL_FIELDS.items():
        assert set(names) <= set(EXTRACTION_SCHEMAS[doc_type].model_fields)


def test_critical_and_gate_keys():
    assert len(ALL_CRITICAL_KEYS) == 18
    assert not any(k.startswith("photo") for k in ALL_CRITICAL_KEYS)
    assert "declarations.water_backup_sublimit" in ALL_CRITICAL_KEYS
    assert "declarations.water_backup_sublimit" not in GATE_CRITICAL_KEYS
    assert len(GATE_CRITICAL_KEYS) == 17
    assert "repair_estimate.total_amount" in GATE_CRITICAL_KEYS


def test_keys():
    assert field_key(DocType.PLUMBER_INVOICE, "total_amount") == "plumber_invoice.total_amount"
    assert doc_key(DocType.FNOL) == "fnol"
    assert doc_key(DocType.PHOTO, 2) == "photo_2"
    assert field_key("photo_2", "room") == "photo_2.room"


def test_inlined_schemas_have_no_refs_so_gemini_accepts_them():
    for schema in EXTRACTION_SCHEMAS.values():
        text = json.dumps(json_schema(schema))
        assert "$ref" not in text and "$defs" not in text
    items = json_schema(RepairEstimateExtraction)["properties"]["line_items"]["items"]
    assert "amount" in items["properties"]


def test_all_fields_optional_so_missing_values_become_null():
    assert PlumberInvoiceExtraction().total_amount is None
    assert RepairEstimateExtraction().line_items == []
    assert PhotoObservation().standing_water is None


def test_room_vocabulary():
    assert ROOM_NAMES == (
        "kitchen",
        "main bathroom",
        "laundry room",
        "basement",
        "hallway",
        "primary bedroom",
    )
