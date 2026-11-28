import pytest

from claims_core.adapters.local_object_store import LocalObjectStore

FAKE_GCS_IMAGE = "fsouza/fake-gcs-server:1.52.2"


@pytest.fixture(scope="module")
def gcs_server():
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.wait_strategies import LogMessageWaitStrategy

    container = (
        DockerContainer(FAKE_GCS_IMAGE)
        .with_command("-scheme http -port 4443")
        .with_exposed_ports(4443)
        .waiting_for(LogMessageWaitStrategy("server started"))
    )
    with container:
        host, port = container.get_container_host_ip(), container.get_exposed_port(4443)
        yield f"http://{host}:{port}"


@pytest.fixture
def gcs_store(gcs_server):
    from google.auth.credentials import AnonymousCredentials
    from google.cloud import storage

    from claims_core.adapters.gcs_object_store import GcsObjectStore

    client = storage.Client(
        project="test",
        credentials=AnonymousCredentials(),
        client_options={"api_endpoint": gcs_server},
    )
    bucket = client.bucket("claims-raw")
    if not bucket.exists():
        client.create_bucket(bucket)
    return GcsObjectStore(client, "claims-raw")


@pytest.fixture(params=["local", "gcs"])
def store(request, tmp_path):
    """The ObjectStore contract: every adapter must pass the same cases."""
    if request.param == "local":
        return LocalObjectStore(tmp_path)
    return request.getfixturevalue("gcs_store")


@pytest.mark.integration
def test_put_then_get_roundtrip(store):
    uri = store.put("claims/CLM-1/fnol.pdf", b"%PDF-1.7")
    assert store.get(uri) == b"%PDF-1.7"


@pytest.mark.integration
def test_overwrite_replaces_content(store):
    store.put("k/doc.pdf", b"a")
    assert store.get(store.put("k/doc.pdf", b"b")) == b"b"


@pytest.mark.integration
def test_missing_object_raises_file_not_found(store):
    uri = store.put("k/exists.pdf", b"x")
    with pytest.raises(FileNotFoundError):
        store.get(uri.replace("exists", "missing"))


def test_local_rejects_paths_outside_root(tmp_path):
    local = LocalObjectStore(tmp_path / "root")
    with pytest.raises(ValueError, match="outside"):
        local.put("../escape.txt", b"x")
    with pytest.raises(ValueError, match="outside"):
        local.get((tmp_path / "other.txt").as_uri())


class _FakeBlob:
    def __init__(self, name):
        self.name = name

    def upload_from_string(self, data):
        self.data = data


class _FakeBucket:
    def blob(self, name):
        return _FakeBlob(name)


class _FakeClient:
    def bucket(self, name):
        return _FakeBucket()


def test_gcs_uris_name_their_bucket_and_foreign_ones_are_rejected():
    from claims_core.adapters.gcs_object_store import GcsObjectStore

    store = GcsObjectStore(_FakeClient(), "claims-raw")
    assert store.put("a/b.pdf", b"x") == "gs://claims-raw/a/b.pdf"
    with pytest.raises(ValueError, match="bucket"):
        store.get("gs://other/a/b.pdf")
    with pytest.raises(ValueError, match="scheme"):
        store.get("file:///tmp/a")
