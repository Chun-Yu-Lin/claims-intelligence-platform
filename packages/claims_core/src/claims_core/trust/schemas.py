"""What we extract from each document type. Ground truth (synthdata) reuses these models."""

from datetime import date
from typing import Any, Literal, get_args

from pydantic import BaseModel, Field

from claims_core.domain.enums import DocType

CauseCategory = Literal[
    "sudden_discharge",
    "gradual_seepage",
    "external_flood",
    "sewer_backup",
    "wear_and_tear",
    "other",
]
DamageType = Literal["water_stain", "standing_water", "mold", "sewage"]
Room = Literal[
    "kitchen", "main bathroom", "laundry room", "basement", "hallway", "primary bedroom", "other"
]
ROOM_NAMES: tuple[str, ...] = get_args(Room)[:-1]


class FnolExtraction(BaseModel):
    policy_number: str | None = Field(None, description="Policy number exactly as printed")
    insured_name: str | None = None
    property_address: str | None = None
    date_of_loss: date | None = Field(None, description="When the damage occurred")
    reported_date: date | None = Field(None, description="When the loss was reported")
    loss_description: str | None = None
    affected_rooms: list[str] = Field(default_factory=list)


class DeclarationsExtraction(BaseModel):
    policy_number: str | None = None
    insured_name: str | None = None
    property_address: str | None = None
    term_start: date | None = Field(None, description="Policy period start date")
    term_end: date | None = Field(None, description="Policy period end date")
    coverage_a_limit: float | None = Field(None, description="Coverage A (Dwelling) limit, USD")
    deductible: float | None = Field(None, description="All-perils deductible, USD")
    endorsements: list[str] = Field(default_factory=list)
    water_backup_sublimit: float | None = Field(
        None, description="Water back-up endorsement sublimit, USD; null if no such endorsement"
    )


class PlumberInvoiceExtraction(BaseModel):
    invoice_number: str | None = None
    vendor_name: str | None = None
    service_date: date | None = None
    cause_category: CauseCategory | None = None
    leak_duration_days: int | None = Field(
        None, description="Days water was leaking; 0 if under a day; null if no leak"
    )
    total_amount: float | None = Field(None, description="Invoice total due, USD")


class MitigationInvoiceExtraction(BaseModel):
    invoice_number: str | None = None
    vendor_name: str | None = None
    start_date: date | None = Field(None, description="First day of water removal and drying")
    end_date: date | None = Field(None, description="Last day of water removal and drying")
    cause_description: str | None = None
    total_amount: float | None = Field(None, description="Invoice total due, USD")


class LineItem(BaseModel):
    description: str | None = None
    quantity: float | None = None
    unit_price: float | None = None
    amount: float | None = None


class RepairEstimateExtraction(BaseModel):
    estimate_date: date | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: float | None = Field(None, description="Sum of line items before tax, USD")
    tax: float | None = Field(None, description="Sales tax, USD")
    total_amount: float | None = Field(None, description="Estimate total including tax, USD")


class AdjusterNotesExtraction(BaseModel):
    inspection_date: date | None = Field(None, description="Date the adjuster inspected the loss")
    observed_cause_category: CauseCategory | None = None
    standing_water_observed: bool | None = None
    affected_rooms: list[str] = Field(default_factory=list)


class PhotoObservation(BaseModel):
    room: Room | None = Field(None, description="Room shown in the photo")
    damage_type: DamageType | None = None
    standing_water: bool | None = Field(None, description="Is water pooled on the floor?")


EXTRACTION_SCHEMAS: dict[DocType, type[BaseModel]] = {
    DocType.FNOL: FnolExtraction,
    DocType.DECLARATIONS: DeclarationsExtraction,
    DocType.PLUMBER_INVOICE: PlumberInvoiceExtraction,
    DocType.MITIGATION_INVOICE: MitigationInvoiceExtraction,
    DocType.REPAIR_ESTIMATE: RepairEstimateExtraction,
    DocType.ADJUSTER_NOTES: AdjusterNotesExtraction,
    DocType.PHOTO: PhotoObservation,
}

# Fields whose correctness decides routing; measured for accuracy and (except photos) required by
# the straight-through gates, with nulls allowed only for NULLABLE_KEYS.
CRITICAL_FIELDS: dict[DocType, tuple[str, ...]] = {
    DocType.FNOL: ("policy_number", "date_of_loss", "reported_date"),
    DocType.DECLARATIONS: (
        "policy_number",
        "term_start",
        "term_end",
        "coverage_a_limit",
        "deductible",
        "water_backup_sublimit",
    ),
    DocType.PLUMBER_INVOICE: (
        "service_date",
        "cause_category",
        "leak_duration_days",
        "total_amount",
    ),
    DocType.MITIGATION_INVOICE: ("start_date", "total_amount"),
    DocType.REPAIR_ESTIMATE: ("subtotal", "tax", "total_amount"),
    DocType.PHOTO: ("standing_water",),
}

# Gate-critical keys whose correct value can be null: no water back-up endorsement, or no leak.
# A Python constant, never schema metadata: anything in the JSON schema is sent to the model and
# changes every cassette key.
NULLABLE_KEYS = frozenset(
    {"declarations.water_backup_sublimit", "plumber_invoice.leak_duration_days"}
)


def doc_key(doc_type: DocType, index: int | None = None) -> str:
    """Key of one document within a claim: the doc type, or photo_<n> for photos."""
    return str(doc_type) if index is None else f"{doc_type}_{index}"


def field_key(doc: DocType | str, field: str) -> str:
    return f"{doc}.{field}"


ALL_CRITICAL_KEYS: tuple[str, ...] = tuple(
    field_key(dt, f) for dt, names in CRITICAL_FIELDS.items() if dt != DocType.PHOTO for f in names
)
GATE_CRITICAL_KEYS: tuple[str, ...] = ALL_CRITICAL_KEYS


def json_schema(model: type[BaseModel]) -> dict[str, Any]:
    """The model's JSON schema with every $ref inlined (no $defs for the LLM to resolve)."""
    schema = model.model_json_schema()
    defs = schema.pop("$defs", {})

    def inline(node: Any) -> Any:
        if isinstance(node, dict):
            if "$ref" in node:
                return inline(defs[node["$ref"].rsplit("/", 1)[1]])
            return {k: inline(v) for k, v in node.items()}
        if isinstance(node, list):
            return [inline(v) for v in node]
        return node

    return inline(schema)


def strict_schema(node: Any) -> Any:
    """Provider strict-mode form (Claude, OpenAI): every object closed and every property
    required; `default` and `title` dropped. Optional values stay as `anyOf [..., null]`."""
    if isinstance(node, list):
        return [strict_schema(n) for n in node]
    if not isinstance(node, dict):
        return node
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key in ("default", "title"):
            continue
        if key == "properties":
            out[key] = {name: strict_schema(sub) for name, sub in value.items()}
        else:
            out[key] = strict_schema(value)
    if out.get("type") == "object":
        out["required"] = list(out.get("properties", {}))
        out["additionalProperties"] = False
    return out
