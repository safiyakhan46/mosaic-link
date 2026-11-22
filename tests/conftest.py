import pytest
import yaml
from pathlib import Path

from mlink.fhirgen import generate
from mlink.ingest import load_fhir_dir

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def cfg():
    return yaml.safe_load(open(ROOT / "config.yaml"))


@pytest.fixture(scope="session")
def fhir_dir(tmp_path_factory):
    return generate(tmp_path_factory.mktemp("fhir"), n=150, seed=3)


@pytest.fixture(scope="session")
def tables(fhir_dir):
    return load_fhir_dir(fhir_dir)
