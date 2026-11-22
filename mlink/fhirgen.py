"""Tiny synthetic FHIR R4 generator (for development, tests and CI).

Writes one transaction Bundle per patient in the same shape Synthea uses
(urn:uuid references, conditional Organization references), so the rest of the
pipeline runs unchanged on real Synthea output. Every person here is invented.

Usage:  python -m mlink.fhirgen data/fhir --n 600 --seed 42
"""
from __future__ import annotations

import argparse
import json
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

GIVEN_M = ["Mohammed", "Abdulrahman", "Abdullah", "Omar", "Faisal", "Khalid", "Yousef", "Ahmed",
           "Ibrahim", "Hamza", "Salman", "Imran", "Rahul", "Arjun", "John", "William", "Robert",
           "James", "Daniel", "Hassan"]
GIVEN_F = ["Fatimah", "Aisha", "Noura", "Sara", "Maryam", "Reem", "Hessa", "Layla", "Zainab",
           "Safiya", "Ayesha", "Priya", "Anjali", "Elizabeth", "Katherine", "Margaret", "Emily",
           "Hannah", "Shahana", "Amal"]
FAMILY = ["Al Qahtani", "Al Otaibi", "Al Ghamdi", "Al Harbi", "Al Zahrani", "Al Shehri", "Al Dossari",
          "Khan", "Siddiqui", "Hussain", "Sheikh", "Qureshi", "Nair", "Menon", "Patel", "Sharma",
          "Smith", "Johnson", "Brown", "Taylor", "Wilson", "Abdullah", "Al Mutairi", "Al Anazi",
          "Rahman", "Ansari", "Farooqui", "Pillai", "Fernandes", "Mathew"]
# fictional sites; patients split their care between them
ORGS = [("ORG-CH", "Central Hospital"), ("ORG-NC", "North Primary Care Clinic"),
        ("ORG-EE", "East Emergency Centre"), ("ORG-SH", "South Specialist Hospital"),
        ("ORG-PC", "West Polyclinic")]
ORG_SYSTEM = "https://example.org/fhir/organization"
# LOINC code, name, unit, normal mean, sd, how frailty shifts it
LABS = [("2160-0", "Creatinine", "mg/dL", 0.9, 0.2, 0.6), ("718-7", "Hemoglobin", "g/dL", 13.5, 1.2, -1.5),
        ("6690-2", "Leukocytes", "10*3/uL", 7.0, 1.5, 2.0), ("2951-2", "Sodium", "mmol/L", 139, 2.5, -1.5),
        ("2823-3", "Potassium", "mmol/L", 4.2, 0.35, 0.3), ("2345-7", "Glucose", "mg/dL", 100, 15, 35)]
CONDITIONS = [("44054006", "Diabetes mellitus type 2"), ("38341003", "Hypertensive disorder"),
              ("431855005", "Chronic kidney disease stage 1"), ("84114007", "Heart failure"),
              ("195967001", "Asthma"), ("10509002", "Acute bronchitis"), ("68566005", "Urinary tract infection"),
              ("444814009", "Viral sinusitis")]
MEDS = [("860975", "Metformin 500 MG Oral Tablet"), ("314076", "Lisinopril 10 MG Oral Tablet"),
        ("197361", "Amlodipine 5 MG Oral Tablet"), ("310965", "Ibuprofen 200 MG Oral Tablet"),
        ("308182", "Amoxicillin 250 MG Oral Capsule"), ("200801", "Furosemide 20 MG Oral Tablet")]
ENC_CLASS = [("AMB", "ambulatory", 0.68), ("EMER", "emergency", 0.22), ("IMP", "inpatient encounter", 0.10)]


def _uuid(rng) -> str:
    return str(uuid.UUID(int=int(rng.integers(0, 2**63)) << 64 | int(rng.integers(0, 2**63)), version=4))


def _entry(resource: dict, rid: str) -> dict:
    resource["id"] = rid
    return {"fullUrl": f"urn:uuid:{rid}", "resource": resource,
            "request": {"method": "POST", "url": resource["resourceType"]}}


def _ts(t: datetime) -> str:
    return t.strftime("%Y-%m-%dT%H:%M:%S+03:00")


def make_patient(rng: np.random.Generator, end: date = date(2026, 6, 30)) -> dict:
    sex = rng.choice(["male", "female"])
    given = rng.choice(GIVEN_M if sex == "male" else GIVEN_F)
    family = rng.choice(FAMILY)
    birth = date(1940, 1, 1) + timedelta(days=int(rng.integers(0, 365 * 62)))
    pid = _uuid(rng)
    patient = {
        "resourceType": "Patient",
        "name": [{"use": "official", "family": str(family), "given": [str(given)]}],
        "gender": str(sex), "birthDate": birth.isoformat(),
        "telecom": [{"system": "phone", "value": f"+9665{rng.integers(10**7, 10**8)}", "use": "mobile"}],
        "address": [{"city": "Riyadh", "postalCode": f"1{rng.integers(1000, 4999)}", "country": "SA"}],
        "identifier": [{"system": "https://github.com/synthetichealth/synthea", "value": pid}],
    }
    entries = [_entry(patient, pid)]

    frailty = float(rng.beta(2, 5))
    site_pref = rng.dirichlet(np.ones(len(ORGS)) * 0.6)  # most patients favour 1-2 sites
    n_enc = 1 + int(rng.poisson(3 + 8 * frailty))
    start = datetime(2016, 7, 1)
    times = sorted(start + timedelta(minutes=int(m)) for m in rng.integers(0, 10 * 525_600, n_enc))
    for t in times:
        if t.date() > end:
            continue
        cls = ENC_CLASS[rng.choice(3, p=[c[2] for c in ENC_CLASS])]
        org = ORGS[rng.choice(len(ORGS), p=site_pref)]
        dur = {"AMB": 0.5, "EMER": 6, "IMP": 24 * float(rng.gamma(2, 2))}[cls[0]]
        eid = _uuid(rng)
        entries.append(_entry({
            "resourceType": "Encounter", "status": "finished",
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": cls[0], "display": cls[1]},
            "subject": {"reference": f"urn:uuid:{pid}"},
            "period": {"start": _ts(t), "end": _ts(t + timedelta(hours=dur))},
            "serviceProvider": {"reference": f"Organization?identifier={ORG_SYSTEM}|{org[0]}", "display": org[1]},
        }, eid))
        n_labs = int(rng.integers(0, 3)) + (4 if cls[0] != "AMB" else 0)
        for k in rng.choice(len(LABS), size=min(n_labs, len(LABS)), replace=False):
            code, name, unit, mu, sd, shift = LABS[k]
            val = round(float(rng.normal(mu + shift * frailty * 2, sd)), 2)
            entries.append(_entry({
                "resourceType": "Observation", "status": "final",
                "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category",
                                          "code": "laboratory"}]}],
                "code": {"coding": [{"system": "http://loinc.org", "code": code, "display": name}]},
                "subject": {"reference": f"urn:uuid:{pid}"}, "encounter": {"reference": f"urn:uuid:{eid}"},
                "effectiveDateTime": _ts(t + timedelta(minutes=30)),
                "valueQuantity": {"value": val, "unit": unit, "system": "http://unitsofmeasure.org", "code": unit},
            }, _uuid(rng)))
        if rng.random() < 0.3 + 0.5 * frailty:
            code, name = CONDITIONS[rng.integers(len(CONDITIONS))]
            entries.append(_entry({
                "resourceType": "Condition",
                "clinicalStatus": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/condition-clinical",
                                               "code": "active"}]},
                "code": {"coding": [{"system": "http://snomed.info/sct", "code": code, "display": name}]},
                "subject": {"reference": f"urn:uuid:{pid}"}, "encounter": {"reference": f"urn:uuid:{eid}"},
                "onsetDateTime": _ts(t),
            }, _uuid(rng)))
        if rng.random() < 0.4:
            code, name = MEDS[rng.integers(len(MEDS))]
            entries.append(_entry({
                "resourceType": "MedicationRequest", "status": "active", "intent": "order",
                "medicationCodeableConcept": {"coding": [{"system": "http://www.nlm.nih.gov/research/umls/rxnorm",
                                                          "code": code, "display": name}]},
                "subject": {"reference": f"urn:uuid:{pid}"}, "encounter": {"reference": f"urn:uuid:{eid}"},
                "authoredOn": _ts(t),
            }, _uuid(rng)))
    return {"resourceType": "Bundle", "type": "transaction", "entry": entries}


def generate_bundles(n: int = 600, seed: int = 42) -> list[dict]:
    rng = np.random.default_rng(seed)
    return [make_patient(rng) for _ in range(n)]


def generate(out_dir: str | Path, n: int = 600, seed: int = 42) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    for i in range(n):
        b = make_patient(rng)
        name = b["entry"][0]["resource"]["name"][0]
        fname = f"{name['given'][0]}_{name['family'].replace(' ', '')}_{i:04d}.json"
        (out / fname).write_text(json.dumps(b))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="data/fhir")
    ap.add_argument("--n", type=int, default=600)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args()
    print(f"Wrote {a.n} synthetic FHIR bundles to {generate(a.out, a.n, a.seed)}")
