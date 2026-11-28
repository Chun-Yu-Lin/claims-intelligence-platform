import logging
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from psycopg_pool import ConnectionPool

from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import ClaimStatus, DocType
from claims_core.domain.models import Claim, Document, ExtractedField, ExtractionRun
from claims_core.ports import LLMClient, ObjectStore
from claims_core.trust.agreement import aggregate_document_runs
from claims_core.trust.checks import run_rule_checks
from claims_core.trust.extractor import ExtractionConfig, LLMCallFailed, extract_document
from claims_core.trust.prompts import PROMPT_VERSION
from claims_core.trust.schemas import doc_key

log = logging.getLogger(__name__)
ACTOR = "system:trust-worker"
EXTRACTABLE = frozenset(DocType)


@dataclass
class WorkerDeps:
    pool: ConnectionPool
    claims: ClaimRepository
    trust: TrustRepository
    store: ObjectStore
    llm: LLMClient
    configs: Sequence[ExtractionConfig]  # one voter per model, in plan order
    owner: str
    max_attempts: int = 3
    concurrency: int = 1


def _keyed_documents(claim_id: str, deps: WorkerDeps) -> list[tuple[Document, str]]:
    keyed, photos = [], 0
    for doc in deps.trust.documents_for_claim(claim_id):  # photos arrive in uri order
        if doc.doc_type not in EXTRACTABLE:
            continue
        if doc.doc_type == DocType.PHOTO:
            photos += 1
            keyed.append((doc, doc_key(DocType.PHOTO, photos)))
        else:
            keyed.append((doc, doc_key(doc.doc_type)))
    return keyed


def _run(doc: Document, data: bytes, config: ExtractionConfig, deps: WorkerDeps) -> ExtractionRun:
    run = deps.trust.find_run(doc.document_id, config.model, PROMPT_VERSION, 1)
    if run is not None:  # cached runs are reused, so a retry never pays twice
        return run
    try:
        run = extract_document(deps.llm, doc, data, run_index=1, config=config)
    except LLMCallFailed as exc:  # a failed call is a disagreeing vote; not saved, so retried later
        log.warning(
            "extraction call failed",
            extra={"extra_fields": {"document_id": str(doc.document_id), "model": config.model}},
        )
        return ExtractionRun(
            document_id=doc.document_id,
            model=config.model,
            prompt_version=PROMPT_VERSION,
            run_index=1,
            output=None,
            error=str(exc)[:500],
        )
    deps.trust.save_run(run)
    return run


def _extract_claim(claim_id: str, deps: WorkerDeps) -> list[ExtractedField]:
    keyed = _keyed_documents(claim_id, deps)
    with ThreadPoolExecutor(max_workers=max(1, deps.concurrency)) as pool:
        futures = {
            (doc.document_id, c.model): pool.submit(_run, doc, data, c, deps)
            for doc, data in ((d, deps.store.get(d.uri)) for d, _ in keyed)
            for c in deps.configs
        }
        fields: list[ExtractedField] = []
        for doc, key in keyed:
            runs = [futures[(doc.document_id, c.model)].result() for c in deps.configs]
            if not any(r.output is not None for r in runs):
                raise RuntimeError(f"every extraction model failed on {key}")
            fields += aggregate_document_runs(
                claim_id,
                doc.doc_type,
                runs,
                created_by=ACTOR,
                key=key,
                planned=len(deps.configs),
            )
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
