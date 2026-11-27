from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from claims_core.domain.enums import CoveragePosition, DocType, Route
from claims_core.domain.models import Policy
from claims_core.trust.schemas import (
    DeclarationsExtraction,
    FnolExtraction,
    PlumberInvoiceExtraction,
)


class Scenario(StrEnum):
    BURST_PIPE = "burst_pipe"
    LONG_TERM_SEEPAGE = "long_term_seepage"
    EXTERNAL_FLOOD = "external_flood"


class TruthClaim(BaseModel):
    model_config = ConfigDict(frozen=True)

    claim_id: str
    scenario: Scenario
    cat_event_code: str
    policy: Policy
    fnol: FnolExtraction
    declarations: DeclarationsExtraction
    plumber_invoice: PlumberInvoiceExtraction
    plumber_narrative: str
    gold_route: Route
    gold_coverage: CoveragePosition
    gold_clauses: tuple[str, ...]

    def doc_truth(self, doc_type: DocType) -> BaseModel:
        return {
            DocType.FNOL: self.fnol,
            DocType.DECLARATIONS: self.declarations,
            DocType.PLUMBER_INVOICE: self.plumber_invoice,
        }[doc_type]
