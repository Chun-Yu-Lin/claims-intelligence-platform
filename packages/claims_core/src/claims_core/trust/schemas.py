"""What we extract from each document type. Ground truth (synthdata) reuses these models."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from claims_core.domain.enums import DocType

CauseCategory = Literal["sudden_discharge", "gradual_seepage", "external_flood", "other"]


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


class PlumberInvoiceExtraction(BaseModel):
    invoice_number: str | None = None
    vendor_name: str | None = None
    service_date: date | None = None
    cause_category: CauseCategory | None = None
    leak_duration_days: int | None = Field(
        None, description="Days water was leaking; 0 if under a day; null if no leak"
    )
    total_amount: float | None = Field(None, description="Invoice total due, USD")


EXTRACTION_SCHEMAS: dict[DocType, type[BaseModel]] = {
    DocType.FNOL: FnolExtraction,
    DocType.DECLARATIONS: DeclarationsExtraction,
    DocType.PLUMBER_INVOICE: PlumberInvoiceExtraction,
}

# Fields whose correctness decides routing; measured for accuracy and required by the gates.
CRITICAL_FIELDS: dict[DocType, tuple[str, ...]] = {
    DocType.FNOL: ("policy_number", "date_of_loss", "reported_date"),
    DocType.DECLARATIONS: (
        "policy_number",
        "term_start",
        "term_end",
        "coverage_a_limit",
        "deductible",
    ),
    DocType.PLUMBER_INVOICE: (
        "service_date",
        "cause_category",
        "leak_duration_days",
        "total_amount",
    ),
}


def field_key(doc_type: DocType, field: str) -> str:
    return f"{doc_type.value}.{field}"


ALL_CRITICAL_KEYS: tuple[str, ...] = tuple(
    field_key(dt, f) for dt, names in CRITICAL_FIELDS.items() for f in names
)
