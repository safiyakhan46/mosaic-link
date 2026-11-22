"""Export linked records in MOSAIC's timeline schema.

Columns match MOSAIC `src/timeline.py`: subject_id, hadm_id, event_time, event_type, code, value
(plus `site`, so each event keeps its provenance). subject_id is the linked cluster,
not a true identity: this is exactly what a real system would know.
"""
import pandas as pd

ENC_TYPE = {"IMP": "admission", "EMER": "emergency", "AMB": "visit"}


def to_mosaic_timeline(encounters: pd.DataFrame, events: pd.DataFrame, clusters: pd.Series) -> pd.DataFrame:
    sid = {c: i for i, c in enumerate(sorted(clusters.unique()), start=1)}
    subj = clusters.map(sid)
    enc = pd.DataFrame({"subject_id": encounters["record_id"].map(subj), "hadm_id": encounters["encounter_id"],
                        "event_time": encounters["start"], "event_type": encounters["enc_class"].map(ENC_TYPE),
                        "code": encounters["enc_class"], "value": None, "site": encounters["org"]})
    evt = pd.DataFrame({"subject_id": events["record_id"].map(subj), "hadm_id": events["encounter_id"],
                        "event_time": events["event_time"], "event_type": events["event_type"],
                        "code": events["code"], "value": events["value"], "site": events["org"]})
    return (pd.concat([enc, evt], ignore_index=True)
              .sort_values(["subject_id", "event_time", "event_type"]).reset_index(drop=True))
