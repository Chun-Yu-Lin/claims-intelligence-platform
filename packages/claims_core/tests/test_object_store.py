import pytest

from claims_core.adapters.local_object_store import LocalObjectStore


def test_put_then_get_roundtrip(tmp_path):
    store = LocalObjectStore(tmp_path)
    uri = store.put("claims/CLM-1/fnol.pdf", b"%PDF-1.7")
    assert uri.startswith("file://")
    assert store.get(uri) == b"%PDF-1.7"


def test_rejects_paths_outside_root(tmp_path):
    store = LocalObjectStore(tmp_path / "root")
    with pytest.raises(ValueError, match="outside"):
        store.put("../escape.txt", b"x")
    with pytest.raises(ValueError, match="outside"):
        store.get((tmp_path / "other.txt").as_uri())
