import logging
from dataclasses import dataclass

from psycopg_pool import ConnectionPool

from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import ClaimStatus, DocType
from claims_core.domain.models import Claim, ExtractedField
from claims_core.ports import LLMClient, ObjectStore
from claims_core.trust.agreement import aggregate_document_runs
from claims_core.trust.checks import run_rule_checks
from claims_core.trust.extractor import ExtractionConfig, extract_document
from claims_core.trust.prompts import PROMPT_VERSION

log = logging.getLogger(__name__)
ACTOR = "system:trust-worker"
EXTRACTABLE = frozenset({DocType.FNOL, DocType.DECLARATIONS, DocType.PLUMBER_INVOICE})


@dataclass
class WorkerDeps:
    pool: ConnectionPool
    claims: ClaimRepository
    trust: TrustRepository
    store: ObjectStore
    llm: LLMClient
    config: ExtractionConfig
    runs_per_doc: int
    owner: str
    max_attempts: int = 3


def _extract_claim(claim_id: str, deps: WorkerDeps) -> list[ExtractedField]:
    fields: list[ExtractedField] = []
    for doc in deps.trust.documents_for_claim(claim_id):
        if doc.doc_type not in EXTRACTABLE:
            continue
        data = deps.store.get(doc.uri)
        runs = []
        for index in range(1, deps.runs_per_doc + 1):
            run = deps.trust.find_run(doc.document_id, deps.config.model, PROMPT_VERSION, index)
            if run is None:
                run = extract_document(deps.llm, doc, data, run_index=index, config=deps.config)
                deps.trust.save_run(run)
            runs.append(run)
        fields += aggregate_document_runs(claim_id, doc.doc_type, runs, created_by=ACTOR)
    return fields


def process_claim(claim: Claim, deps: WorkerDeps) -> None:
    if claim.status == ClaimStatus.RECEIVED:
        fields = _extract_claim(claim.claim_id, deps)
        with deps.pool.connection() as conn, conn.transaction():
            deps.trust.save_fields(fields, conn=conn)
            deps.claims.transition(
                claim.claim_id,
                ClaimStatus.EXTRACTED,
                actor=ACTOR,
                reason=f"{len(fields)} fields",
                conn=conn,
            )
    latest = deps.trust.latest_fields(claim.claim_id)
    checks = run_rule_checks(claim.claim_id, {k: f.value for k, f in latest.items()})
    flagged = sum(not c.passed for c in checks)
    with deps.pool.connection() as conn, conn.transaction():
        deps.trust.save_checks(checks, conn=conn)
        deps.claims.transition(
            claim.claim_id,
            ClaimStatus.CHECKED,
            actor=ACTOR,
            reason=f"{flagged} check(s) flagged",
            conn=conn,
        )


def run_once(deps: WorkerDeps) -> bool:
    deps.claims.requeue_failed(max_attempts=deps.max_attempts, actor=ACTOR)
    claim = deps.claims.lease_next([ClaimStatus.RECEIVED, ClaimStatus.EXTRACTED], owner=deps.owner)
    if claim is None:
        return False
    try:
        process_claim(claim, deps)
        log.info("claim checked", extra={"extra_fields": {"claim_id": claim.claim_id}})
    except Exception as exc:
        log.exception("claim failed", extra={"extra_fields": {"claim_id": claim.claim_id}})
        deps.claims.transition(
            claim.claim_id,
            ClaimStatus.FAILED,
            actor=ACTOR,
            reason=f"{type(exc).__name__}: {exc}"[:500],
        )
    return True
