"""FHIR R4 Bundles -> flat tables.

Reads a folder of *.json Bundles (Synthea `output/fhir`, or mlink.fhirgen output) and
returns pandas DataFrames: patients, encounters, events (labs, conditions, medications).
Only the fields MOSAIC needs are kept; everything is keyed by FHIR resource id.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

SKIP_FILES = ("hospitalInformation", "practitionerInformation")  # Synthea side files


def _ref_id(ref: str | None) -> str | None:
    """'urn:uuid:abc' -> 'abc'; 'Patient/abc' -> 'abc'; 'Organization?identifier=sys|X' -> 'X'."""
    if not ref:
        return None
    if "|" in ref:
        return ref.rsplit("|", 1)[1]
    return ref.rsplit(":", 1)[-1].rsplit("/", 1)[-1]


def _coding(cc: dict | None) -> tuple[str | None, str | None]:
    if not cc or not cc.get("coding"):
        return None, None
    c = cc["coding"][0]
    return c.get("code"), c.get("display")


def _clean_name(s: str | None) -> str | None:
    # Synthea appends digits to names ("Abe604"); strip them
    return re.sub(r"\d+", "", s).strip() if s else s


def _patient(r: dict) -> dict:
    name = next((n for n in r.get("name", []) if n.get("use") in (None, "official")), (r.get("name") or [{}])[0])
    phone = next((t.get("value") for t in r.get("telecom", []) if t.get("system") == "phone"), None)
    addr = (r.get("address") or [{}])[0]
    return {"patient_id": r["id"], "given": _clean_name((name.get("given") or [None])[0]),
            "family": _clean_name(name.get("family")), "birth_date": r.get("birthDate"),
            "sex": r.get("gender"), "postcode": addr.get("postalCode"), "phone": phone,
            "deceased": r.get("deceasedDateTime")}


def read_bundle(path: Path) -> tuple[list, list, list]:
    return parse_bundle(json.loads(Path(path).read_text()))


def parse_bundle(bundle: dict) -> tuple[list, list, list]:
    pats, encs, evts = [], [], []
    for e in bundle.get("entry", []):
        r = e.get("resource", {})
        rt = r.get("resourceType")
        if rt == "Patient":
            pats.append(_patient(r))
        elif rt == "Encounter":
            cls = r.get("class")
            cls = cls[0] if isinstance(cls, list) else cls  # R5 uses a list
            cls_code = (cls or {}).get("code") or _coding(cls)[0]
            encs.append({"encounter_id": r["id"], "patient_id": _ref_id(r["subject"]["reference"]),
                         "org": _ref_id((r.get("serviceProvider") or {}).get("reference")),
                         "enc_class": cls_code, "start": r["period"]["start"],
                         "end": r["period"].get("end")})
        elif rt in ("Observation", "Condition", "MedicationRequest"):
            if rt == "Observation":
                if "valueQuantity" not in r:
                    continue  # keep numeric observations (labs, vitals) only
                code, disp = _coding(r.get("code"))
                t, val, etype = r.get("effectiveDateTime"), r["valueQuantity"].get("value"), "lab"
            elif rt == "Condition":
                code, disp = _coding(r.get("code"))
                t, val, etype = r.get("onsetDateTime") or r.get("recordedDate"), None, "condition"
            else:
                code, disp = _coding(r.get("medicationCodeableConcept"))
                t, val, etype = r.get("authoredOn"), None, "medication"
            evts.append({"patient_id": _ref_id(r["subject"]["reference"]),
                         "encounter_id": _ref_id((r.get("encounter") or {}).get("reference")),
                         "event_type": etype, "event_time": t, "code": code, "display": disp, "value": val})
    return pats, encs, evts


def load_fhir_dir(folder: str | Path) -> dict[str, pd.DataFrame]:
    files = sorted(p for p in Path(folder).glob("*.json") if not p.name.startswith(SKIP_FILES))
    if not files:
        raise FileNotFoundError(f"No FHIR *.json bundles in {folder}")
    return tables_from_bundles(json.loads(f.read_text()) for f in files)


def tables_from_bundles(bundles) -> dict[str, pd.DataFrame]:
    """Same as load_fhir_dir, from Bundle dicts already in memory (used by the web app)."""
    P, E, V = [], [], []
    for b in bundles:
        p, e, v = parse_bundle(b)
        P += p; E += e; V += v
    if not P:
        raise ValueError("No Patient resources found in the bundles")
    pats, encs, evts = pd.DataFrame(P), pd.DataFrame(E), pd.DataFrame(V)
    for df, cols in [(encs, ["start", "end"]), (evts, ["event_time"])]:
        for c in cols:
            df[c] = pd.to_datetime(df[c], utc=True, format="ISO8601")
    # events need a site: inherit the encounter's organisation
    evts = evts.merge(encs[["encounter_id", "org"]], on="encounter_id", how="left")
    return {"patients": pats, "encounters": encs, "events": evts}
