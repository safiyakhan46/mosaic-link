"""Figures (synthetic data only)."""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

SITE, DET, PROB = "#9AA5B1", "#F2A541", "#1F6FB2"


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=200)
    plt.close(fig)


def fig_fragmentation(truth: pd.DataFrame, path):
    n = truth.groupby("patient_id").size().value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(5.5, 3.3))
    ax.bar(n.index.astype(str), n.values / n.sum(), color=PROB)
    ax.set(title="How fragmented is care? Sites per patient", xlabel="Number of sites holding a record",
           ylabel="Share of patients")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def fig_weights(pairs: pd.DataFrame, truth: pd.DataFrame, threshold_weight: float, path):
    t = truth.set_index("record_id")["patient_id"]
    same = t.loc[pairs["record_id_l"]].values == t.loc[pairs["record_id_r"]].values
    fig, ax = plt.subplots(figsize=(6.5, 3.5))
    bins = np.linspace(pairs["weight"].min(), pairs["weight"].max(), 50)
    ax.hist(pairs.loc[~same, "weight"], bins=bins, color=SITE, label="different people")
    ax.hist(pairs.loc[same, "weight"], bins=bins, color=PROB, alpha=0.8, label="same person")
    ax.axvline(threshold_weight, color="#333", lw=1, ls="--", label="threshold")
    ax.set(title="Match weights of candidate pairs (truth used only for colour)",
           xlabel="Match weight (log2 m/u, summed over fields)", ylabel="Candidate pairs")
    ax.legend(frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def fig_completeness(summary: pd.DataFrame, path):
    labels = {"site_only": "Site alone", "deterministic": "Exact-match linkage",
              "probabilistic": "Probabilistic linkage"}
    colors = {"site_only": SITE, "deterministic": DET, "probabilistic": PROB}
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    for i, r in enumerate(summary.itertuples()):
        ax.barh(i, r.mean_completeness, color=colors[r.view])
        ax.text(r.mean_completeness + 0.01, i, f"{r.mean_completeness:.0%} of prior history "
                f"· {r.share_under_half:.0%} see < half", va="center", fontsize=8)
    ax.set_yticks(range(len(summary)), [labels[v] for v in summary["view"]])
    ax.invert_yaxis()
    ax.set(xlim=(0, 1.75), xticks=[0, .25, .5, .75, 1], xlabel="Mean share of prior encounters visible",
           title="At an emergency or inpatient visit, how much history can be seen?")
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def fig_stress(stress: pd.DataFrame, path):
    fig, ax = plt.subplots(figsize=(6, 3.5))
    for method, col in [("probabilistic", PROB), ("deterministic", DET)]:
        d = stress[stress.method == method]
        ax.plot(d["noise_multiplier"], d["f1"], marker="o", color=col, label=f"{method} F1")
        if method == "probabilistic":
            ax.plot(d["noise_multiplier"], d["precision"], ls=":", color=col, label="probabilistic precision")
    ax.set(title="Robustness: linkage F1 as data entry gets worse", xlabel="Noise multiplier (1 = default)",
           ylabel="Score", ylim=(0, 1.02))
    ax.legend(frameon=False, fontsize=8)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)


def fig_example(timeline: pd.DataFrame, records: pd.DataFrame, clusters: pd.Series, path):
    """Pick a linked person (3+ sites) whose demographics differ most between sites;
    show their fragments on one time axis, coloured by site, with each site's spelling."""
    r = records.assign(cluster=records["record_id"].map(clusters))
    r["key"] = r["given"] + "|" + r["family"] + "|" + r["birth_date"]
    g = r.groupby("cluster").agg(n=("record_id", "size"), variants=("key", "nunique"))
    cid = g[g.n >= 3].sort_values(["variants", "n"], ascending=False).index[0]
    members = r[r["cluster"] == cid]
    sid = sorted(clusters.unique()).index(cid) + 1
    tl = timeline[(timeline.subject_id == sid)]
    tl = tl[tl.event_type.isin(["visit", "emergency", "admission", "lab", "condition", "medication"])]
    rows = ["visit", "emergency", "admission", "condition", "medication", "lab"]
    sites = sorted(tl["site"].unique())
    cmap = dict(zip(sites, plt.cm.tab10.colors))
    fig, ax = plt.subplots(figsize=(9, 3.4))
    for i, et in enumerate(rows):
        d = tl[tl.event_type == et]
        ax.scatter(d["event_time"], [i] * len(d), c=[cmap[s] for s in d["site"]], s=18 if et == "lab" else 36, alpha=0.8)
    ax.set_yticks(range(len(rows)), rows)
    from matplotlib.lines import Line2D
    label = {m.site: f"{m.site}: {m.given} {m.family}, {m.birth_date}" for m in members.itertuples()}
    ax.legend(handles=[Line2D([], [], marker="o", ls="", color=cmap[s], label=label[s]) for s in sites],
              frameon=False, fontsize=7, loc="upper left", bbox_to_anchor=(1, 1),
              title="How each site recorded them", title_fontsize=7)
    ax.set_title(f"One synthetic patient, reconstructed from {len(members)} site records", fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    _save(fig, path)
