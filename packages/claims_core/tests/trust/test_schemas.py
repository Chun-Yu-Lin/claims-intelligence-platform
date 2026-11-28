import json

from claims_core.domain.enums import DocType
from claims_core.trust.schemas import (
    ALL_CRITICAL_KEYS,
    CRITICAL_FIELDS,
    EXTRACTION_SCHEMAS,
    GATE_CRITICAL_KEYS,
    NULLABLE_KEYS,
    ROOM_NAMES,
    PhotoObservation,
    PlumberInvoiceExtraction,
    RepairEstimateExtraction,
    doc_key,
    field_key,
    json_schema,
    strict_schema,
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
    assert GATE_CRITICAL_KEYS == ALL_CRITICAL_KEYS
    assert {
        "declarations.water_backup_sublimit",
        "plumber_invoice.leak_duration_days",
    } == NULLABLE_KEYS
    assert set(GATE_CRITICAL_KEYS) >= NULLABLE_KEYS


def _objects(node):
    if isinstance(node, dict):
        if node.get("type") == "object":
            yield node
        for v in node.values():
            yield from _objects(v)
    elif isinstance(node, list):
        for v in node:
            yield from _objects(v)


def test_strict_schema_closes_every_object_and_requires_every_property():
    for schema in EXTRACTION_SCHEMAS.values():
        original = json_schema(schema)
        strict = strict_schema(original)
        for obj in _objects(strict):
            assert obj["additionalProperties"] is False
            assert obj["required"] == list(obj.get("properties", {}))
        assert '"default"' not in json.dumps(strict)
        assert set(strict["properties"]) == set(original["properties"])
        assert original == json_schema(schema)  # the input is not mutated


def test_strict_schema_keeps_a_property_named_title():
    schema = {"type": "object", "title": "X", "properties": {"title": {"type": "string"}}}
    assert strict_schema(schema) == {
        "type": "object",
        "properties": {"title": {"type": "string"}},
        "required": ["title"],
        "additionalProperties": False,
    }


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
