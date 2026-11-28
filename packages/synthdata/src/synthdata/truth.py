from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from claims_core.domain.enums import CoveragePosition, DocType, Route
from claims_core.domain.models import Policy
from claims_core.trust.schemas import (
    GATE_CRITICAL_KEYS,
    AdjusterNotesExtraction,
    DeclarationsExtraction,
    FnolExtraction,
    MitigationInvoiceExtraction,
    PhotoObservation,
    PlumberInvoiceExtraction,
    RepairEstimateExtraction,
    doc_key,
    field_key,
)


class Scenario(StrEnum):
    BURST_PIPE = "burst_pipe"
    INFLATED_ESTIMATE = "inflated_estimate"
    WATER_BACKUP_ENDORSED = "water_backup_endorsed"
    WATER_BACKUP_UNENDORSED = "water_backup_unendorsed"
    LONG_TERM_SEEPAGE = "long_term_seepage"
    EXTERNAL_FLOOD = "external_flood"
    WEAR_AND_TEAR = "wear_and_tear"
    LAPSED_POLICY = "lapsed_policy"


TEXT_DOC_TYPES: tuple[DocType, ...] = (
    DocType.FNOL,
    DocType.DECLARATIONS,
    DocType.PLUMBER_INVOICE,
    DocType.MITIGATION_INVOICE,
    DocType.REPAIR_ESTIMATE,
    DocType.ADJUSTER_NOTES,
)
TEXT_DOC_KEYS: tuple[str, ...] = tuple(str(dt) for dt in TEXT_DOC_TYPES)


class _Frozen(BaseModel):
    model_config = ConfigDict(frozen=True)


class FormatStyle(_Frozen):
    date_style: Literal["us", "iso", "long", "day_first"] = "us"
    amount_style: Literal["usd", "plain_usd"] = "usd"
    policy_style: Literal["plain", "spaced"] = "plain"


CLEAN_STYLE = FormatStyle()


class DocMess(_Frozen):
    scan: bool = False
    format_style: FormatStyle | None = None
    missing_field: str | None = None

    @property
    def transforms(self) -> tuple[str, ...]:
        out = []
        if self.scan:
            out.append("scan")
        if self.format_style is not None:
            out.append("format_variation")
        if self.missing_field is not None:
            out.append("missing_field")
        return tuple(out)


class PhotoTruth(_Frozen):
    library_id: str
    observation: PhotoObservation


class TruthClaim(_Frozen):
    claim_id: str
    scenario: Scenario
    split: Literal["dev", "test"]
    cat_event_code: str
    policy: Policy
    fnol: FnolExtraction
    declarations: DeclarationsExtraction
    plumber_invoice: PlumberInvoiceExtraction
    mitigation_invoice: MitigationInvoiceExtraction
    mitigation_line_items: tuple[tuple[str, float], ...]
    repair_estimate: RepairEstimateExtraction
    estimate_vendor: str
    adjuster_notes: AdjusterNotesExtraction
    photos: tuple[PhotoTruth, ...]
    supported_estimate_total: float
    messy: bool
    mess: dict[str, DocMess] = Field(default_factory=dict)
    narratives: dict[str, str] = Field(default_factory=dict)
    gold_route: Route
    gold_coverage: CoveragePosition
    gold_clauses: tuple[str, ...]

    @property
    def claimed_amount(self) -> float:
        return round(
            self.mitigation_invoice.total_amount
            + self.plumber_invoice.total_amount
            + self.repair_estimate.total_amount,
            2,
        )

    def document_keys(self) -> list[tuple[str, DocType]]:
        keys = [(str(dt), dt) for dt in TEXT_DOC_TYPES]
        keys += [(doc_key(DocType.PHOTO, i), DocType.PHOTO) for i in range(1, len(self.photos) + 1)]
        return keys

    def canonical(self, key: str) -> BaseModel:
        """The document's true content before any mess is applied."""
        if key.startswith("photo_"):
            return self.photos[int(key.split("_")[1]) - 1].observation
        return getattr(self, key)

    def doc_mess(self, key: str) -> DocMess:
        return self.mess.get(key, DocMess())

    def gold(self, key: str) -> dict[str, Any]:
        """What a perfect extractor returns for this document as printed (JSON values)."""
        values = self.canonical(key).model_dump(mode="json")
        missing = self.doc_mess(key).missing_field
        if missing is not None:
            values[missing] = [] if isinstance(values[missing], list) else None
        return values

    def mess_removed_gate_fact(self) -> bool:
        """True if a missing_field transform blanked a fact the straight-through gate needs."""
        return any(
            m.missing_field is not None and field_key(key, m.missing_field) in GATE_CRITICAL_KEYS
            for key, m in self.mess.items()
        )

    def accepted_routes(self) -> frozenset[Route]:
        """Gold route, plus DESK when the mess removed a gate-critical fact."""
        extra = {Route.DESK} if self.mess_removed_gate_fact() else set()
        return frozenset({self.gold_route, *extra})

    def accepted_coverages(self) -> frozenset[CoveragePosition]:
        """Gold coverage, plus NEEDS_INFO when the mess removed a gate-critical fact."""
        extra = {CoveragePosition.NEEDS_INFO} if self.mess_removed_gate_fact() else set()
        return frozenset({self.gold_coverage, *extra})
