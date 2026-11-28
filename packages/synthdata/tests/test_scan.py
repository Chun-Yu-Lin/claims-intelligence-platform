import io

from pypdf import PdfReader

from synthdata.narratives import attach_narratives
from synthdata.render import render_document
from synthdata.sampler import generate_claims
from synthdata.scan import scan_pdf

TRUTH = attach_narratives(generate_claims(4, seed=5)[0], None)


def test_scan_is_deterministic_image_only_and_keeps_pages():
    pdf = render_document(TRUTH, "repair_estimate")
    first = scan_pdf(pdf, seed="7:CLM-00001:repair_estimate")
    assert first == scan_pdf(pdf, seed="7:CLM-00001:repair_estimate")
    assert first != scan_pdf(pdf, seed="7:CLM-00001:other")
    assert first.startswith(b"%PDF")
    scanned = PdfReader(io.BytesIO(first))
    assert len(scanned.pages) == len(PdfReader(io.BytesIO(pdf)).pages)
    assert all(not (page.extract_text() or "").strip() for page in scanned.pages)
    assert len(first) < 2_000_000
