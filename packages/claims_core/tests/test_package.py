import claims_core


def test_package_exposes_version():
    assert claims_core.__version__ == "0.1.0"
