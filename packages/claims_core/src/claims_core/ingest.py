"""Load a synthetic dataset (manifest + PDFs) into the object store and Postgres."""

import argparse
import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from psycopg_pool import ConnectionPool

from claims_core.adapters.local_object_store import LocalObjectStore
from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.connection import create_pool
from claims_core.db.policy_repo import PolicyRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import DocType
from claims_core.domain.models import Document, Policy
from claims_core.ports import ObjectStore
from claims_core.settings import CoreSettings


@dataclass
class IngestReport:
    created: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def ingest(
    data_dir: Path,
    *,
    pool: ConnectionPool,
    store: ObjectStore,
    actor: str = "system:ingest",
    split: str | None = None,
    limit: int | None = None,
) -> IngestReport:
    claims, policies, trust = ClaimRepository(pool), PolicyRepository(pool), TrustRepository(pool)
    for line in (data_dir / "policies.jsonl").read_text().splitlines():
        policies.upsert(Policy.model_validate_json(line))

    entries = [json.loads(line) for line in (data_dir / "manifest.jsonl").read_text().splitlines()]
    if split is not None:
        entries = [e for e in entries if e.get("split") == split]
    if limit is not None:
        entries = entries[:limit]

    report = IngestReport()
    for entry in entries:
        claim_id = entry["claim_id"]
        if claims.get_claim(claim_id) is not None:
            report.skipped.append(claim_id)
            continue
        documents = []
        for d in entry["documents"]:
            data = (data_dir / d["path"]).read_bytes()
            uri = store.put(f"claims/{claim_id}/{Path(d['path']).name}", data)
            documents.append(
                Document(
                    claim_id=claim_id,
                    doc_type=DocType(d["doc_type"]),
                    uri=uri,
                    sha256=hashlib.sha256(data).hexdigest(),
                    page_count=d["page_count"],
                )
            )
        with pool.connection() as conn, conn.transaction():
            claims.create_claim(
                claim_id=claim_id,
                policy_number=entry["policy_number"],
                reported_date=date.fromisoformat(entry["reported_date"]),
                cat_event_code=entry.get("cat_event_code"),
                actor=actor,
                conn=conn,
            )
            for doc in documents:
                trust.add_document(doc, conn=conn)
        report.created.append(claim_id)
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest a synthetic claims dataset")
    parser.add_argument("--data-dir", type=Path, default=Path("data/synth/v2"))
    parser.add_argument("--split", choices=["dev", "test"], default=None)
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    settings = CoreSettings()
    pool = create_pool(settings.database_url)
    try:
        report = ingest(
            args.data_dir,
            pool=pool,
            store=LocalObjectStore(settings.object_store_root),
            split=args.split,
            limit=args.limit,
        )
    finally:
        pool.close()
    print(f"created {len(report.created)} claim(s), skipped {len(report.skipped)} existing")
