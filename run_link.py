"""mosaic-link end to end: FHIR -> fragment across sites -> link -> evaluate -> MOSAIC timeline.

Usage:  python run_link.py                  (synthetic bundles generated if data/fhir is empty)
        python run_link.py --fhir path/to/synthea/output/fhir
        python run_link.py --no-stress      (skip the noise sweep)
Outputs: reports/summary.md, reports/*.csv, reports/figures/*.png,
         reports/mosaic_timeline.csv (git-ignored; MOSAIC schema)
"""
import argparse
import math
from pathlib import Path

import pandas as pd
import yaml

from mlink import figures
from mlink.evaluate import history_completeness, linkage_metrics, summarise_completeness
from mlink.fhirgen import generate
from mlink.fragment import fragment
from mlink.ingest import load_fhir_dir
from mlink.link import link_deterministic, link_probabilistic
from mlink.timeline import to_mosaic_timeline

NOISE_KEYS = ["p_given_variant", "p_given_typo", "p_family_variant", "p_family_typo", "p_dob_swap",
              "p_dob_year_typo", "p_sex_missing", "p_postcode_change", "p_phone_missing", "p_phone_change"]


def scaled(frag_cfg: dict, k: float) -> dict:
    return {**frag_cfg, **{key: min(0.95, frag_cfg[key] * k) for key in NOISE_KEYS}}


def run_once(tables, frag_cfg, link_cfg):
    F = fragment(tables, frag_cfg)
    prob, pairs, params, lam = link_probabilistic(F["records"], link_cfg["match_probability"], link_cfg["em_iterations"])
    det = link_deterministic(F["records"])
    return F, prob, det, pairs, params, lam


def main(config="config.yaml", fhir=None, stress=True):
    cfg = yaml.safe_load(open(config))
    fhir_dir = Path(fhir or cfg["fhir_dir"])
    if not any(fhir_dir.glob("*.json")):
        g = cfg["generate"]
        print(f"No bundles in {fhir_dir}: generating {g['n_patients']} synthetic patients")
        generate(fhir_dir, g["n_patients"], g["seed"])
    out, figdir = Path("reports"), Path("reports/figures")
    figdir.mkdir(parents=True, exist_ok=True)

    tables = load_fhir_dir(fhir_dir)
    F, prob, det, pairs, params, lam = run_once(tables, cfg["fragment"], cfg["link"])
    rec, truth = F["records"], F["truth"]
    site_only = pd.Series(rec["record_id"].values, index=rec["record_id"].values)

    metrics = pd.DataFrame([
        {"method": "probabilistic (Fellegi-Sunter + EM)", **linkage_metrics(prob, truth, pairs)},
        {"method": "deterministic (exact given+family+DOB)", **linkage_metrics(det, truth)},
    ])
    comp = history_completeness(F["encounters"], truth,
                                {"site_only": site_only, "deterministic": det, "probabilistic": prob})
    comp_s = summarise_completeness(comp)

    stress_rows = []
    if stress:
        for k in [0.5, 1, 1.5, 2, 3]:
            Fk, pk, dk, ck, _, _ = run_once(tables, scaled(cfg["fragment"], k), cfg["link"])
            for name, c in [("probabilistic", pk), ("deterministic", dk)]:
                m = linkage_metrics(c, Fk["truth"])
                stress_rows.append({"noise_multiplier": k, "method": name,
                                    **{x: m[x] for x in ["precision", "recall", "f1", "clusters_merging_two_people"]}})
    stress_df = pd.DataFrame(stress_rows)

    timeline = to_mosaic_timeline(F["encounters"], F["events"], prob)
    timeline.to_csv(out / "mosaic_timeline.csv", index=False)
    metrics.round(4).to_csv(out / "linkage_metrics.csv", index=False)
    comp_s.round(4).to_csv(out / "history_completeness.csv", index=False)
    params.round(4).to_csv(out / "fs_parameters.csv", index=False)
    if len(stress_df):
        stress_df.round(4).to_csv(out / "stress.csv", index=False)
        figures.fig_stress(stress_df, figdir / "04_stress.png")

    thr_w = math.log2(cfg["link"]["match_probability"] / (1 - cfg["link"]["match_probability"]) * (1 - lam) / lam)
    figures.fig_fragmentation(truth, figdir / "01_fragmentation.png")
    figures.fig_weights(pairs, truth, thr_w, figdir / "02_match_weights.png")
    figures.fig_completeness(comp_s, figdir / "03_history_completeness.png")
    figures.fig_example(timeline, rec, prob, figdir / "05_example_patient.png")

    n_pat, n_rec = truth["patient_id"].nunique(), len(rec)
    md = ["# mosaic-link results (auto-generated)", "",
          f"Source: `{fhir_dir}` · {n_pat} patients → {n_rec} site records "
          f"({n_rec / n_pat:.2f} per patient) · {len(pairs)} candidate pairs after blocking · "
          f"EM match prior λ = {lam:.3f}", "",
          "## Linkage quality", metrics.round(3).to_markdown(index=False), "",
          "## History completeness at emergency/inpatient encounters", comp_s.round(3).to_markdown(index=False), "",
          "## Fellegi-Sunter parameters (learned)", params.round(3).to_markdown(index=False)]
    if len(stress_df):
        md += ["", "## Stress test (all noise rates × multiplier)", stress_df.round(3).to_markdown(index=False)]
    (out / "summary.md").write_text("\n".join(md))
    print("\n".join(md))
    return metrics, comp_s, stress_df


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--fhir", default=None)
    ap.add_argument("--no-stress", action="store_true")
    a = ap.parse_args()
    main(a.config, a.fhir, not a.no_stress)
