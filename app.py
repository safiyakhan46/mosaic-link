"""MOSAIC-Link web demo: rebuild one patient's history from records scattered across providers.

Run locally:  streamlit run app.py
All data is synthetic (generated in memory) unless you upload your own Synthea FHIR bundles.
"""
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import yaml

from mlink.evaluate import history_completeness, linkage_metrics, summarise_completeness
from mlink.fhirgen import generate_bundles
from mlink.fragment import fragment
from mlink.ingest import tables_from_bundles
from mlink.link import link_deterministic, link_probabilistic
from mlink.timeline import to_mosaic_timeline

st.set_page_config(page_title="MOSAIC · capstone demo", page_icon="🧩", layout="wide")
CFG = yaml.safe_load(open(Path(__file__).parent / "config.yaml"))
NOISE_KEYS = [k for k in CFG["fragment"] if k.startswith("p_")]
SITE_NAMES = {"ORG-CH": "Central Hospital", "ORG-NC": "North Primary Care", "ORG-EE": "East Emergency Centre",
              "ORG-SH": "South Specialist Hospital", "ORG-PC": "West Polyclinic"}
VIEW_LABEL = {"site_only": "One site alone", "deterministic": "Exact-match linkage",
              "probabilistic": "Probabilistic linkage"}


# ------------------------------------------------------------------ pipeline (cached)
@st.cache_data(show_spinner=False)
def synthetic_tables(n: int, seed: int):
    return tables_from_bundles(generate_bundles(n, seed))


@st.cache_data(show_spinner=False)
def uploaded_tables(raw: tuple[bytes, ...]):
    return tables_from_bundles(json.loads(b) for b in raw)


@st.cache_data(show_spinner=False)
def run(tables: dict, noise: float, threshold: float, frag_seed: int):
    frag_cfg = {**CFG["fragment"], "seed": frag_seed,
                **{k: min(0.95, CFG["fragment"][k] * noise) for k in NOISE_KEYS}}
    F = fragment(tables, frag_cfg)
    rec, truth = F["records"], F["truth"]
    prob, pairs, params, lam = link_probabilistic(rec, threshold, CFG["link"]["em_iterations"])
    det = link_deterministic(rec)
    site_only = pd.Series(rec["record_id"].values, index=rec["record_id"].values)
    metrics = {"probabilistic": linkage_metrics(prob, truth, pairs), "deterministic": linkage_metrics(det, truth)}
    comp = summarise_completeness(history_completeness(
        F["encounters"], truth, {"site_only": site_only, "deterministic": det, "probabilistic": prob}))
    t = truth.set_index("record_id")["patient_id"]
    pairs["same_person"] = t.loc[pairs["record_id_l"]].values == t.loc[pairs["record_id_r"]].values
    timeline = to_mosaic_timeline(F["encounters"], F["events"], prob)
    return dict(records=rec, truth=truth, encounters=F["encounters"], prob=prob, det=det, pairs=pairs,
                params=params, lam=lam, metrics=metrics, comp=comp, timeline=timeline)


# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("Controls")
    source = st.radio("Data", ["Synthetic patients", "Upload FHIR bundles"], help=(
        "Synthetic: generated in your browser session, nobody real. Upload: Synthea output/fhir *.json files."))
    if source == "Synthetic patients":
        n = st.slider("Patients", 100, 600, 300, 50)
        seed = st.number_input("Population seed", 0, 9999, 42)
        files = None
    else:
        files = st.file_uploader("FHIR R4 Bundles (.json)", type="json", accept_multiple_files=True)
    st.divider()
    noise = st.slider("Data-entry noise (× default)", 0.0, 3.0, 1.0, 0.25, help=(
        "Scales every error rate: name variants and typos, day/month swaps, moves, missing phone numbers."))
    threshold = st.slider("Match threshold (posterior probability)", 0.50, 0.999, 0.90, 0.005, help=(
        "Higher = fewer wrong merges but more missed links."))
    frag_seed = st.number_input("Fragmentation seed", 0, 9999, 7)
    st.divider()
    st.caption("Built by **Safiya Salman Khan** · [Code](https://github.com/safiyakhan46/mosaic-link) · "
               "[Portfolio](https://safiyakhan.netlify.app)")

if source == "Upload FHIR bundles":
    if not files:
        st.info("Upload one or more FHIR R4 Bundle .json files (for example Synthea `output/fhir`), "
                "or switch back to synthetic patients.")
        st.stop()
    try:
        tables = uploaded_tables(tuple(f.getvalue() for f in files))
    except Exception as e:  # noqa: BLE001 - show any parsing problem to the user
        st.error(f"Could not read those files as FHIR Bundles: {e}")
        st.stop()
else:
    tables = synthetic_tables(n, int(seed))

with st.spinner("Fragmenting records across sites and linking them back together…"):
    R = run(tables, noise, threshold, int(frag_seed))

# ------------------------------------------------------------------ header
st.title("🧩 MOSAIC · capstone demo")
st.markdown("**MOSAIC** asks whether stitching a patient's scattered records into one longitudinal history "
            "improves prediction of future deterioration. It has two modules:\n"
            "1. **Reconstruct** the history across providers (live below, on synthetic patients). "
            "A patient seen at four providers has four records, each with its own number and its own spelling of "
            "the name; a from-scratch **Fellegi–Sunter** linker rebuilds one person from them.\n"
            "2. **Predict** deterioration from that history. Pilot results on the MIMIC-IV demo are in the "
            "**🏥 Prediction pilot** tab.")

comp = R["comp"].set_index("view")
m = R["metrics"]
n_pat, n_rec = R["truth"]["patient_id"].nunique(), len(R["records"])
cards = [
    ("Site records → real patients", f"{n_rec} → {n_pat}", f"{n_rec / n_pat:.1f} records per patient"),
    ("Prior history visible at one site", f"{comp.loc['site_only', 'mean_completeness']:.1%}",
     "measured at emergency and inpatient visits"),
    ("…after exact-match linkage", f"{comp.loc['deterministic', 'mean_completeness']:.1%}",
     f"links found (recall): {m['deterministic']['recall']:.1%}"),
    ("…after probabilistic linkage", f"{comp.loc['probabilistic', 'mean_completeness']:.1%}",
     f"precision {m['probabilistic']['precision']:.1%} · recall {m['probabilistic']['recall']:.1%}"),
]
for col, (label, value, note) in zip(st.columns(4), cards):
    col.metric(label, value)
    col.caption(note)

tab1, tab2, tab3, tab5, tab4 = st.tabs(["🔎 One patient", "📊 Linkage quality", "⚙️ Learned weights",
                                        "🏥 Prediction pilot", "📖 How it works"])

# ------------------------------------------------------------------ tab 1: one patient
with tab1:
    rec = R["records"].assign(cluster=R["records"]["record_id"].map(R["prob"]))
    rec["key"] = rec["given"] + "|" + rec["family"] + "|" + rec["birth_date"]
    g = rec.groupby("cluster").agg(n=("record_id", "size"), variants=("key", "nunique"),
                                   first_name=("given", "first"), family=("family", "first"))
    g = g[g.n >= 2].sort_values(["variants", "n"], ascending=False)
    if g.empty:
        st.warning("No patient was linked across sites at these settings.")
    else:
        options = {c: f"{r.first_name} {r.family} · {r.n} sites · {r.variants} spelling(s)" for c, r in g.head(60).iterrows()}
        cid = st.selectbox("Choose a reconstructed patient (most inconsistent records first)",
                           list(options), format_func=options.get)
        members = rec[rec["cluster"] == cid]
        truth = R["truth"].set_index("record_id")["patient_id"]
        correct = truth.loc[members["record_id"]].nunique() == 1
        complete = len(members) == (truth == truth.loc[members["record_id"].iloc[0]]).sum()

        left, right = st.columns([1.1, 1])
        with left:
            st.subheader("How each site recorded this person")
            show = members[["site", "record_id", "given", "family", "birth_date", "sex", "postcode", "phone"]].copy()
            show["site"] = show["site"].map(lambda s: SITE_NAMES.get(s, s))
            show.columns = ["Site", "Local MRN", "Given", "Family", "Birth date", "Sex", "Postcode", "Phone"]
            st.dataframe(show, hide_index=True, use_container_width=True)
            if correct and complete:
                st.success("Ground-truth check: all of this person's records found, and no one else's.")
            elif correct:
                st.warning("Ground-truth check: correct so far, but some of this person's records were missed.")
            else:
                st.error("Ground-truth check: this cluster wrongly merges more than one person.")
        with right:
            st.subheader("What each site can see")
            enc = R["encounters"][R["encounters"]["record_id"].isin(members["record_id"])]
            per_site = enc.groupby("org").size().rename(lambda s: SITE_NAMES.get(s, s))
            fig = px.bar(x=per_site.values, y=per_site.index, orientation="h",
                         labels={"x": "Encounters held", "y": ""}, height=260)
            fig.add_vline(x=len(enc), line_dash="dash", annotation_text=f"whole history: {len(enc)}")
            fig.update_layout(margin=dict(l=0, r=10, t=10, b=0))
            st.plotly_chart(fig, use_container_width=True)

        st.subheader("Reconstructed timeline")
        sid = sorted(R["prob"].unique()).index(cid) + 1
        tl = R["timeline"][R["timeline"]["subject_id"] == sid].copy()
        tl["site"] = tl["site"].map(lambda s: SITE_NAMES.get(s, s))
        tl["detail"] = tl["code"].astype(str) + np.where(tl["value"].notna(), " = " + tl["value"].astype(str), "")
        order = ["visit", "emergency", "admission", "condition", "medication", "lab"]
        fig = px.scatter(tl, x="event_time", y="event_type", color="site", hover_data=["detail"],
                         category_orders={"event_type": order}, height=330)
        fig.update_traces(marker=dict(size=11, opacity=0.8))
        fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), yaxis_title="", xaxis_title="", legend_title="Site")
        st.plotly_chart(fig, use_container_width=True)

# ------------------------------------------------------------------ tab 2: quality
with tab2:
    a, b = st.columns(2)
    with a:
        st.subheader("Exact matching vs probabilistic")
        q = pd.DataFrame(R["metrics"])[["probabilistic", "deterministic"]].loc[
            ["precision", "recall", "f1", "patients_fully_reconstructed", "clusters_merging_two_people"]]
        q.columns = ["Probabilistic", "Exact match"]
        q.index = ["Precision (links that are right)", "Recall (true links found)", "F1",
                   "Patients fully rebuilt", "Clusters wrongly merging two people"]
        q = q.astype(float).apply(lambda row: row.map("{:.0f}".format) if row.name.startswith("Clusters")
                                  else row.map("{:.1%}".format), axis=1)
        st.dataframe(q, use_container_width=True)
        cp = R["comp"].copy()
        cp["view"] = cp["view"].map(VIEW_LABEL)
        fig = px.bar(cp, x="mean_completeness", y="view", orientation="h", text_auto=".1%", height=230,
                     labels={"mean_completeness": "Share of prior history visible at acute visits", "view": ""})
        fig.update_layout(xaxis_range=[0, 1], xaxis_tickformat=".0%", margin=dict(l=0, r=0, t=10, b=0))
        st.plotly_chart(fig, use_container_width=True)
        st.caption(f"Blocking reduced the comparisons to {m['probabilistic']['candidate_pairs']:,} candidate pairs "
                   f"and kept {m['probabilistic']['blocking_recall']:.1%} of true links.")
    with b:
        st.subheader("Match weights of candidate pairs")
        lam = R["lam"]
        thr_w = math.log2(threshold / (1 - threshold) * (1 - lam) / lam)
        p = R["pairs"].assign(truth=np.where(R["pairs"]["same_person"], "same person", "different people"))
        fig = px.histogram(p, x="weight", color="truth", nbins=60, barmode="overlay", opacity=0.75, height=380,
                           color_discrete_map={"same person": "#1F6FB2", "different people": "#9AA5B1"},
                           labels={"weight": "Match weight (bits of evidence)", "truth": ""})
        fig.add_vline(x=thr_w, line_dash="dash", annotation_text="threshold")
        fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Colour uses the hidden ground truth; the linker never sees it. "
                   "Move the threshold or noise in the sidebar and watch the two humps overlap.")

# ------------------------------------------------------------------ tab 3: weights
with tab3:
    st.subheader("What the model learned, without labels (EM)")
    pr = R["params"].copy()
    lvl = {("given", 0): "different", ("given", 1): "similar", ("given", 2): "exact",
           ("family", 0): "different", ("family", 1): "similar", ("family", 2): "exact",
           ("dob", 0): "different", ("dob", 1): "swapped / one part off", ("dob", 2): "exact"}
    pr["level_name"] = [lvl.get((f, l), "agree" if l == 1 else "disagree") for f, l in zip(pr["field"], pr["level"])]
    pr["label"] = pr["field"] + ": " + pr["level_name"]
    fig = go.Figure(go.Bar(x=pr["weight"], y=pr["label"], orientation="h",
                           marker_color=np.where(pr["weight"] > 0, "#1F6FB2", "#D64545")))
    fig.update_layout(height=480, margin=dict(l=0, r=0, t=10, b=0), xaxis_title="Weight = log2(m / u)",
                      yaxis=dict(autorange="reversed"))
    st.plotly_chart(fig, use_container_width=True)
    st.markdown(f"**m** = how often the same person agrees at this level; **u** = how often two different people "
                f"do by chance. Estimated match share among candidate pairs: **λ = {lam:.2f}**.")
    st.dataframe(pr[["field", "level_name", "m", "u", "weight"]].round(3), hide_index=True, use_container_width=True)

# ------------------------------------------------------------------ tab 5: MOSAIC prediction pilot
with tab5:
    st.subheader("Module 2: does longitudinal history improve deterioration prediction?")
    st.markdown("Pilot on the open-access **MIMIC-IV Clinical Database Demo** (100 patients; 260 discharges; "
                "61 outcome events). Outcome: ICU stay or in-hospital death within 365 days of discharge. "
                "Models: logistic regression and LightGBM, evaluated with 5×5 cross-validation grouped by patient. "
                "Only aggregate results are shown here, never patient data. "
                "[Code and full write-up](https://github.com/safiyakhan46/mosaic).")
    k1, k2, k3 = st.columns(3)
    k1.metric("AUPRC, index admission only", "0.377")
    k1.caption("logistic regression")
    k2.metric("AUPRC, with cross-visit history", "0.475")
    k2.caption("Δ +0.099 · patient-bootstrap 95% CI −0.010 to +0.185")
    k3.metric("Discharges confidently ruled out", "18% → 28%")
    k3.caption("at a guaranteed 90% coverage (conformal prediction)")
    st.info("**Honest reading:** the gain is consistently positive (96% of bootstrap resamples) but not yet "
            "conclusive with 95 patients. Full MIMIC-IV access (in progress) is the next step.")
    pilot = Path(__file__).parent / "docs" / "mosaic_pilot"
    a, b = st.columns(2)
    a.image(str(pilot / "02_h1_isolated_vs_longitudinal.png"),
            caption="H1: isolated vs longitudinal features", use_container_width=True)
    b.image(str(pilot / "03_h2_subgroups.png"),
            caption="H2: the gain sits in patients with 3+ prior admissions", use_container_width=True)
    a, b = st.columns(2)
    a.image(str(pilot / "06_r2_h1_bootstrap.png"),
            caption="R2: uncertainty of the H1 gain, resampling patients", use_container_width=True)
    b.image(str(pilot / "07_r3_conformal.png"),
            caption="R3: when the model can commit to low or high risk", use_container_width=True)
    st.image(str(pilot / "05_r1_calibration.png"),
             caption="R1: raw scores over-predict risk; cross-fitted recalibration fixes the average",
             use_container_width=True)

# ------------------------------------------------------------------ tab 4: explainer
with tab4:
    st.markdown("""
**1. Fragment.** Each patient's FHIR encounters are split by provider. Every site gets its own record number and
types the demographics independently: transliteration (*Mohammed / Muhammad*), nicknames (*William / Bill*),
"Al" prefixes (*Al Qahtani / Alqahtani*), typos, swapped day and month, moves, missing phone numbers.
The true identity is stored separately and used only to score the result.

**2. Block.** Comparing every record with every other is too slow, so only pairs sharing a cheap key are compared
(same soundex surname + birth year, same birth date, same phone, or same soundex given name + postcode),
and never two records from the same site.

**3. Compare and weigh (Fellegi–Sunter).** Each field gets an agreement level. Agreeing on something rare
(a phone number) is strong evidence; agreeing on something common (sex) is weak. Weights are learned
without labels: *u* from random pairs, *m* by expectation–maximisation.

**4. Cluster.** Pairs above the threshold are merged, strongest first, with one rule: a cluster can never hold
two records from the same site.

**5. Measure what matters clinically.** At each emergency or inpatient visit, how much of the patient's earlier
history can be seen?

**Limitations.** The error rates are simulated, not measured from real registration data, and there is no
national ID field (in practice a national ID or Iqama number would dominate when present). At high noise,
wrong merges rise, so a deployed system would send borderline pairs to human review.
""")
    st.download_button("Download the reconstructed timeline (MOSAIC schema, CSV)",
                       R["timeline"].to_csv(index=False).encode(), "mosaic_timeline.csv", "text/csv")
