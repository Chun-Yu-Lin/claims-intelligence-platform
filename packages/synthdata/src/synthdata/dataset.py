import io
import json
from pathlib import Path

from pypdf import PdfReader

from synthdata.render import render_packet
from synthdata.sampler import generate_claims


def write_dataset(out: Path, *, n: int, seed: int) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    with (
        (out / "manifest.jsonl").open("w") as manifest,
        (out / "policies.jsonl").open("w") as policies,
    ):
        for truth in generate_claims(n, seed):
            claim_dir = out / "claims" / truth.claim_id
            claim_dir.mkdir(parents=True, exist_ok=True)
            documents = []
            for doc_type, pdf in render_packet(truth).items():
                path = claim_dir / f"{doc_type.value}.pdf"
                path.write_bytes(pdf)
                documents.append(
                    {
                        "doc_type": doc_type.value,
                        "path": str(path.relative_to(out)),
                        "page_count": len(PdfReader(io.BytesIO(pdf)).pages),
                    }
                )
            truth_path = claim_dir / "truth.json"
            truth_path.write_text(truth.model_dump_json(indent=2))
            entry = {
                "claim_id": truth.claim_id,
                "policy_number": truth.policy.policy_number,
                "reported_date": truth.fnol.reported_date.isoformat(),
                "cat_event_code": truth.cat_event_code,
                "scenario": truth.scenario.value,
                "truth_path": str(truth_path.relative_to(out)),
                "documents": documents,
            }
            manifest.write(json.dumps(entry) + "\n")
            policies.write(truth.policy.model_dump_json() + "\n")
    return out
