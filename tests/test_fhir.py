"""Generated bundles are valid FHIR; the reader copes with Synthea's quirks."""
import json

from fhir.resources.R4B.bundle import Bundle

from mlink.ingest import load_fhir_dir


def test_generated_bundles_validate_against_fhir_r4b(fhir_dir):
    files = sorted(fhir_dir.glob("*.json"))[:40]
    for f in files:
        Bundle.model_validate(json.loads(f.read_text()))


def test_ingest_shapes(tables):
    assert tables["patients"]["patient_id"].is_unique
    assert set(tables["events"]["event_type"]) == {"lab", "condition", "medication"}
    assert tables["events"]["org"].notna().all()          # every event inherits a site
    assert tables["encounters"]["start"].dt.tz is not None


def test_synthea_quirks(tmp_path):
    """Digits in names, conditional Organization refs, R5-style list class, Synthea side files."""
    b = {"resourceType": "Bundle", "type": "transaction", "entry": [
        {"fullUrl": "urn:uuid:p1", "resource": {"resourceType": "Patient", "id": "p1",
         "name": [{"use": "official", "family": "Wehner319", "given": ["Abe604"]}],
         "gender": "male", "birthDate": "1970-01-02"}},
        {"fullUrl": "urn:uuid:e1", "resource": {"resourceType": "Encounter", "id": "e1",
         "class": [{"coding": [{"code": "IMP"}]}], "subject": {"reference": "urn:uuid:p1"},
         "period": {"start": "2020-01-01T10:00:00-05:00"},
         "serviceProvider": {"reference": "Organization?identifier=https://github.com/synthetichealth/synthea|abc-123"}}},
        {"fullUrl": "urn:uuid:o1", "resource": {"resourceType": "Observation", "id": "o1",
         "code": {"coding": [{"system": "http://loinc.org", "code": "2160-0"}]},
         "subject": {"reference": "urn:uuid:p1"}, "encounter": {"reference": "urn:uuid:e1"},
         "effectiveDateTime": "2020-01-01T11:00:00-05:00", "valueQuantity": {"value": 1.4}}},
        {"fullUrl": "urn:uuid:o2", "resource": {"resourceType": "Observation", "id": "o2",
         "code": {"coding": [{"code": "72166-2"}]}, "subject": {"reference": "urn:uuid:p1"},
         "valueCodeableConcept": {"coding": [{"code": "x"}]}}},
    ]}
    (tmp_path / "Abe_Wehner.json").write_text(json.dumps(b))
    (tmp_path / "hospitalInformation123.json").write_text("{}")
    t = load_fhir_dir(tmp_path)
    p = t["patients"].iloc[0]
    assert (p["given"], p["family"]) == ("Abe", "Wehner")
    e = t["encounters"].iloc[0]
    assert (e["org"], e["enc_class"]) == ("abc-123", "IMP")
    assert len(t["events"]) == 1 and t["events"].iloc[0]["org"] == "abc-123"   # non-numeric obs skipped
