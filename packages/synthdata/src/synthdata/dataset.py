"""Write a dataset: truth.json, rendered (and possibly scanned) documents, photos, manifest."""

import io
import json
from collections.abc import Mapping
from pathlib import Path

from pypdf import PdfReader

from claims_core.domain.enums import DocType
from synthdata.narratives import attach_narratives
from synthdata.photos import PhotoLibrary
from synthdata.render import render_document
from synthdata.sampler import generate_claims
from synthdata.scan import scan_pdf
from synthdata.truth import TruthClaim


def _page_count(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)


def _document_bytes(
    truth: TruthClaim, key: str, doc_type: DocType, photos: PhotoLibrary, seed: int
) -> tuple[str, bytes, int]:
    if doc_type == DocType.PHOTO:
        photo = truth.photos[int(key.split("_")[1]) - 1]
        return f"{key}.jpg", photos.get(photo.library_id), 1
    pdf = render_document(truth, key)
    if truth.doc_mess(key).scan:
        pdf = scan_pdf(pdf, seed=f"{seed}:{truth.claim_id}:{key}")
    return f"{key}.pdf", pdf, _page_count(pdf)


def write_dataset(
    out: Path,
    *,
    n: int,
    seed: int,
    narratives: Mapping[tuple[str, str], dict] | None,
    photos: PhotoLibrary,
) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    with (
        (out / "manifest.jsonl").open("w") as manifest,
        (out / "policies.jsonl").open("w") as policies,
    ):
        for truth in generate_claims(n, seed):
            truth = attach_narratives(truth, narratives)
            claim_dir = out / "claims" / truth.claim_id
            claim_dir.mkdir(parents=True, exist_ok=True)
            documents = []
            for key, doc_type in truth.document_keys():
                name, data, pages = _document_bytes(truth, key, doc_type, photos, seed)
                path = claim_dir / name
                path.write_bytes(data)
                documents.append(
                    {
                        "doc_key": key,
                        "doc_type": doc_type.value,
                        "path": str(path.relative_to(out)),
                        "page_count": pages,
                        "mess": list(truth.doc_mess(key).transforms),
                    }
                )
            truth_path = claim_dir / "truth.json"
            truth_path.write_text(truth.model_dump_json(indent=2))
            manifest.write(
                json.dumps(
                    {
                        "claim_id": truth.claim_id,
                        "split": truth.split,
                        "scenario": truth.scenario.value,
                        "messy": truth.messy,
                        "policy_number": truth.policy.policy_number,
                        "reported_date": truth.fnol.reported_date.isoformat(),
                        "cat_event_code": truth.cat_event_code,
                        "truth_path": str(truth_path.relative_to(out)),
                        "documents": documents,
                    }
                )
                + "\n"
            )
            policies.write(truth.policy.model_dump_json() + "\n")
    return out
