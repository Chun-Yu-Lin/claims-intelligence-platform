import hashlib
import io
import json

import pytest
from pypdf import PdfReader

from synthdata.dataset import write_dataset
from synthdata.photos import PhotoLibrary
from synthdata.sampler import generate_claims
from synthdata.testing import build_fake_library
from synthdata.truth import TEXT_DOC_KEYS, TruthClaim


@pytest.fixture(scope="module")
def library(tmp_path_factory):
    return PhotoLibrary(build_fake_library(tmp_path_factory.mktemp("photos")))


def file_hashes(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_layout_and_byte_identical_rebuild(tmp_path, library):
    a = write_dataset(tmp_path / "a", n=4, seed=11, narratives=None, photos=library)
    b = write_dataset(tmp_path / "b", n=4, seed=11, narratives=None, photos=library)
    assert file_hashes(a) == file_hashes(b)

    manifest = [json.loads(line) for line in (a / "manifest.jsonl").read_text().splitlines()]
    assert len(manifest) == 4
    assert len((a / "policies.jsonl").read_text().splitlines()) == 4
    first = manifest[0]
    keys = [d["doc_key"] for d in first["documents"]]
    assert keys[:6] == list(TEXT_DOC_KEYS) and keys[6] == "photo_1"
    for d in first["documents"]:
        data = (a / d["path"]).read_bytes()
        if d["doc_type"] == "photo":
            assert data[:2] == b"\xff\xd8" and d["page_count"] == 1
        else:
            assert data.startswith(b"%PDF") and d["page_count"] >= 1
    truth = TruthClaim.model_validate_json((a / first["truth_path"]).read_text())
    assert truth.claim_id == first["claim_id"] and set(truth.narratives)
    assert first["split"] == truth.split and first["scenario"] == truth.scenario.value


def test_scanned_documents_are_image_only(tmp_path, library):
    seed = next(
        s for s in range(200) if any(m.scan for c in generate_claims(2, s) for m in c.mess.values())
    )
    out = write_dataset(tmp_path / "s", n=2, seed=seed, narratives=None, photos=library)
    scanned = [
        d
        for line in (out / "manifest.jsonl").read_text().splitlines()
        for d in json.loads(line)["documents"]
        if "scan" in d["mess"]
    ]
    assert scanned
    for d in scanned:
        reader = PdfReader(io.BytesIO((out / d["path"]).read_bytes()))
        assert not "".join(page.extract_text() or "" for page in reader.pages).strip()
