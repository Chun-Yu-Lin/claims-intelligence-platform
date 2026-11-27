import io
import json

from pypdf import PdfReader

from claims_core.domain.enums import DocType
from synthdata.dataset import write_dataset
from synthdata.render import render_packet
from synthdata.sampler import generate_claims
from synthdata.truth import TruthClaim


def pdf_text(data: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(data)).pages)


def test_render_packet_produces_three_pdfs_with_truth_values():
    truth = generate_claims(1, seed=11)[0]
    packet = render_packet(truth)
    assert set(packet) == {DocType.FNOL, DocType.DECLARATIONS, DocType.PLUMBER_INVOICE}
    assert truth.policy.policy_number in pdf_text(packet[DocType.FNOL])
    assert truth.fnol.date_of_loss.strftime("%m/%d/%Y") in pdf_text(packet[DocType.FNOL])
    assert f"{truth.plumber_invoice.total_amount:,.2f}" in pdf_text(packet[DocType.PLUMBER_INVOICE])


def test_write_dataset_layout(tmp_path):
    out = write_dataset(tmp_path / "v1", n=4, seed=5)
    manifest = [json.loads(line) for line in (out / "manifest.jsonl").read_text().splitlines()]
    assert len(manifest) == 4
    assert len((out / "policies.jsonl").read_text().splitlines()) == 4
    first = manifest[0]
    assert {d["doc_type"] for d in first["documents"]} == {
        "fnol",
        "declarations",
        "plumber_invoice",
    }
    for doc in first["documents"]:
        assert (out / doc["path"]).read_bytes().startswith(b"%PDF")
        assert doc["page_count"] >= 1
    truth = TruthClaim.model_validate_json((out / first["truth_path"]).read_text())
    assert truth.claim_id == first["claim_id"]
