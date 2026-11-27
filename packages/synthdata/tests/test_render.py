import io

import pytest
from pypdf import PdfReader

from synthdata.narratives import attach_narratives
from synthdata.photos import PhotoLibrary
from synthdata.render import render_document, render_packet
from synthdata.sampler import generate_claims
from synthdata.testing import build_fake_library
from synthdata.truth import TEXT_DOC_KEYS, DocMess, FormatStyle

TRUTH = attach_narratives(generate_claims(8, seed=5)[0], None)


def text(pdf: bytes) -> str:
    return "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    return PhotoLibrary(build_fake_library(tmp_path_factory.mktemp("photos")))


def test_packet_has_six_pdfs_then_the_photos(library):
    packet = render_packet(TRUTH, library)
    assert list(packet)[:6] == list(TEXT_DOC_KEYS)
    assert all(packet[k].startswith(b"%PDF") for k in TEXT_DOC_KEYS)
    assert len(packet) == 6 + len(TRUTH.photos)


def test_clean_documents_print_the_truth():
    fnol = text(render_document(TRUTH, "fnol"))
    assert TRUTH.policy.policy_number in fnol
    assert f"{TRUTH.fnol.date_of_loss:%m/%d/%Y}" in fnol
    estimate = text(render_document(TRUTH, "repair_estimate"))
    assert f"${TRUTH.repair_estimate.total_amount:,.2f}" in estimate
    mitigation = text(render_document(TRUTH, "mitigation_invoice"))
    assert f"${TRUTH.mitigation_invoice.total_amount:,.2f}" in mitigation
    assert "Notes:" in text(render_document(TRUTH, "adjuster_notes"))  # template narrative


def test_format_variation_changes_printing_not_truth():
    style = FormatStyle(date_style="long", amount_style="plain_usd", policy_style="spaced")
    truth = TRUTH.model_copy(
        update={
            "mess": {
                "fnol": DocMess(format_style=style),
                "repair_estimate": DocMess(format_style=style),
            }
        }
    )
    fnol = text(render_document(truth, "fnol"))
    loss = truth.fnol.date_of_loss
    assert f"{loss:%b} {loss.day}, {loss.year}" in fnol
    assert truth.policy.policy_number.replace("-", " ") in fnol
    estimate = text(render_document(truth, "repair_estimate"))
    assert f"{truth.repair_estimate.total_amount:.2f} USD" in estimate


def test_missing_field_is_omitted_from_the_page():
    truth = TRUTH.model_copy(
        update={
            "mess": {
                "fnol": DocMess(missing_field="reported_date"),
                "repair_estimate": DocMess(missing_field="tax"),
            }
        }
    )
    assert "Date reported" not in text(render_document(truth, "fnol"))
    assert "Sales tax" not in text(render_document(truth, "repair_estimate"))


def test_declarations_show_the_endorsement_and_sublimit():
    truth = next(
        attach_narratives(c, None)
        for c in generate_claims(40, seed=5)
        if c.declarations.water_backup_sublimit
    )
    decl = text(render_document(truth, "declarations"))
    assert "HO 04 95" in decl
    assert f"${truth.declarations.water_backup_sublimit:,.2f}" in decl


def test_narratives_must_be_attached_first():
    with pytest.raises(ValueError, match="attach_narratives"):
        render_document(generate_claims(1, seed=5)[0], "plumber_invoice")
