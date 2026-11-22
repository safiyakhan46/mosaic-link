"""How well was each patient's history reconstructed?

Linkage quality  pairwise precision / recall / F1, blocking recall, patients fully
                 reconstructed, clusters that wrongly merge two people.
History          for every emergency or inpatient encounter, how much of the patient's
completeness     prior history (earlier encounters at any site) is visible, under three
                 views: the site alone, deterministic linkage, probabilistic linkage.
                 Wrongly merged history (another person's visits) is counted separately.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd


def _pairs(clusters: pd.Series) -> set:
    out = set()
    for _, g in clusters.groupby(clusters):
        if len(g) > 1:
            out |= set(itertools.combinations(sorted(g.index), 2))
    return out


def linkage_metrics(clusters: pd.Series, truth: pd.DataFrame, candidate_pairs: pd.DataFrame | None = None) -> dict:
    t = truth.set_index("record_id")["patient_id"]
    true, pred = _pairs(t), _pairs(clusters.loc[t.index])
    tp = len(true & pred)
    prec = tp / len(pred) if pred else 1.0
    rec = tp / len(true) if true else 1.0
    df = pd.DataFrame({"cluster": clusters.loc[t.index], "patient": t})
    per_cluster = df.groupby("cluster")["patient"].nunique()
    per_patient = df.groupby("patient")["cluster"].nunique()
    cluster_size = df.groupby("cluster").size()
    pat_size = df.groupby("patient").size()
    full = [(per_patient[p] == 1) and (cluster_size[df.loc[df.patient == p, "cluster"].iloc[0]] == pat_size[p])
            for p in pat_size.index]
    out = {"precision": prec, "recall": rec, "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
           "true_pairs": len(true), "predicted_pairs": len(pred),
           "patients_fully_reconstructed": float(np.mean(full)),
           "multi_site_patients_fully_reconstructed": float(np.mean([f for f, n in zip(full, pat_size) if n > 1])),
           "clusters_merging_two_people": int((per_cluster > 1).sum())}
    if candidate_pairs is not None:
        cand = set(zip(candidate_pairs["record_id_l"], candidate_pairs["record_id_r"]))
        cand |= {(b, a) for a, b in cand}
        out["blocking_recall"] = len({p for p in true if p in cand}) / len(true)
        out["candidate_pairs"] = len(candidate_pairs)
    return out


def history_completeness(encounters: pd.DataFrame, truth: pd.DataFrame, views: dict[str, pd.Series]) -> pd.DataFrame:
    """One row per (view, acute encounter): prior encounters truly visible / truly existing."""
    e = encounters.merge(truth, on="record_id")[["encounter_id", "record_id", "patient_id", "start", "enc_class"]]
    acute = e[e["enc_class"].isin(["EMER", "IMP"])]
    rows = []
    for view, clusters in views.items():
        e2 = e.assign(cluster=e["record_id"].map(clusters))
        by_cluster = {c: g for c, g in e2.groupby("cluster")}
        by_patient = {p: g for p, g in e2.groupby("patient_id")}
        for a in acute.itertuples():
            truth_prior = by_patient[a.patient_id]
            n_true = int((truth_prior["start"] < a.start).sum())
            if n_true == 0:
                continue
            visible = by_cluster[clusters[a.record_id]]
            visible = visible[visible["start"] < a.start]
            rows.append({"view": view, "encounter_id": a.encounter_id, "prior_true": n_true,
                         "prior_visible_correct": int((visible["patient_id"] == a.patient_id).sum()),
                         "prior_visible_wrong": int((visible["patient_id"] != a.patient_id).sum())})
    d = pd.DataFrame(rows)
    d["completeness"] = d["prior_visible_correct"] / d["prior_true"]
    return d


def summarise_completeness(d: pd.DataFrame) -> pd.DataFrame:
    return d.groupby("view", sort=False).agg(
        acute_encounters=("encounter_id", "size"),
        mean_completeness=("completeness", "mean"),
        share_complete=("completeness", lambda s: (s >= 0.999).mean()),
        share_under_half=("completeness", lambda s: (s < 0.5).mean()),
        wrong_history_events=("prior_visible_wrong", "sum")).reset_index()
