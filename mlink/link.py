"""Probabilistic record linkage (Fellegi-Sunter), written from scratch.

1. Normalise   lower-case, letters only; family names also compared without an 'al'/'el' prefix.
2. Block       only compare pairs sharing a cheap key (union of 4 keys) and coming from
               different sites (a site holds one record per patient).
3. Compare     each field -> agreement level (exact / close / different / missing).
4. Weigh       m = P(level | match), u = P(level | non-match). u from random pairs,
               m and the match prior by EM on the blocked pairs. Weight = sum log2(m/u).
5. Cluster     accept pairs above a posterior threshold; merge greedily by weight with a
               constraint: a cluster never holds two records from the same site.
Also: a deterministic baseline (exact given + family + birth date) for comparison.
"""
from __future__ import annotations

import re

import jellyfish
import numpy as np
import pandas as pd

FIELDS = ["given", "family", "dob", "sex", "postcode", "phone"]
N_LEVELS = {"given": 3, "family": 3, "dob": 3, "sex": 2, "postcode": 2, "phone": 2}


# ---------------------------------------------------------------- normalise
def _norm(s) -> str:
    return re.sub(r"[^a-z]", "", str(s).lower()) if isinstance(s, str) and s else ""


def _strip_al(s: str) -> str:
    return re.sub(r"^(al|el)(?=[a-z]{3,})", "", s)


def prepare(records: pd.DataFrame) -> pd.DataFrame:
    r = records.copy()
    r["g"] = r["given"].map(_norm)
    r["f"] = r["family"].map(_norm)
    r["f2"] = r["f"].map(_strip_al)
    r["by"] = r["birth_date"].str[:4]
    r["sx_f"] = r["f2"].map(lambda s: jellyfish.soundex(s) if s else "")
    r["sx_g"] = r["g"].map(lambda s: jellyfish.soundex(s) if s else "")
    r["ph"] = r["phone"].fillna("").str.replace(r"\D", "", regex=True)
    return r.reset_index(drop=True)


# ---------------------------------------------------------------- block
BLOCK_KEYS = [("sx_f", "by"), ("birth_date",), ("ph",), ("sx_g", "postcode")]


def block(r: pd.DataFrame) -> pd.DataFrame:
    out = []
    for keys in BLOCK_KEYS:
        d = r[["record_id", "site", *keys]].copy()
        d = d[(d[list(keys)] != "").all(axis=1) & d[list(keys)].notna().all(axis=1)]
        m = d.merge(d, on=list(keys), suffixes=("_l", "_r"))
        m = m[(m["record_id_l"] < m["record_id_r"]) & (m["site_l"] != m["site_r"])]
        out.append(m[["record_id_l", "record_id_r"]])
    return pd.concat(out).drop_duplicates().reset_index(drop=True)


# ---------------------------------------------------------------- compare
def _dob_level(a: str, b: str) -> int:
    if a == b:
        return 2
    ya, ma, da = a.split("-"); yb, mb, db = b.split("-")
    swapped = ya == yb and ma == db and da == mb
    one_off = sum(x != y for x, y in [(ya, yb), (ma, mb), (da, db)]) == 1
    return 1 if swapped or one_off else 0


def _name_level(a: str, b: str, close: float) -> int:
    if not a or not b:
        return -1
    if a == b:
        return 2
    return 1 if jellyfish.jaro_winkler_similarity(a, b) >= close else 0


def compare(r: pd.DataFrame, pairs: pd.DataFrame) -> np.ndarray:
    """-> int array (n_pairs, n_fields); -1 = missing on either side."""
    idx = pd.Series(r.index, index=r["record_id"])
    L = r.loc[idx[pairs["record_id_l"]].values].reset_index(drop=True)
    R = r.loc[idx[pairs["record_id_r"]].values].reset_index(drop=True)
    G = np.empty((len(pairs), len(FIELDS)), dtype=int)
    for i in range(len(pairs)):
        l, rr = L.iloc[i], R.iloc[i]
        fam = max(_name_level(l.f, rr.f, 0.88), _name_level(l.f2, rr.f2, 0.88))
        G[i] = [
            _name_level(l.g, rr.g, 0.85),
            fam,
            _dob_level(l.birth_date, rr.birth_date),
            -1 if not (isinstance(l.sex, str) and isinstance(rr.sex, str)) else int(l.sex == rr.sex),
            -1 if not (l.postcode and rr.postcode) else int(l.postcode == rr.postcode),
            -1 if not (l.ph and rr.ph) else int(l.ph == rr.ph),
        ]
    return G


# ---------------------------------------------------------------- weigh
def estimate_u(r: pd.DataFrame, n: int = 20000, seed: int = 0) -> list[np.ndarray]:
    """u-probabilities from random cross-site pairs (virtually all non-matches)."""
    rng = np.random.default_rng(seed)
    a, b = rng.integers(0, len(r), n), rng.integers(0, len(r), n)
    keep = r["site"].values[a] != r["site"].values[b]
    pairs = pd.DataFrame({"record_id_l": r["record_id"].values[a[keep]],
                          "record_id_r": r["record_id"].values[b[keep]]})
    return _level_probs(compare(r, pairs))


def _level_probs(G: np.ndarray, w: np.ndarray | None = None, smooth: float = 1.0) -> list[np.ndarray]:
    w = np.ones(len(G)) if w is None else w
    probs = []
    for j, f in enumerate(FIELDS):
        counts = np.array([w[G[:, j] == k].sum() for k in range(N_LEVELS[f])]) + smooth
        probs.append(counts / counts.sum())
    return probs


def _loglik(G, probs) -> np.ndarray:
    ll = np.zeros(len(G))
    for j in range(len(FIELDS)):
        obs = G[:, j] >= 0
        ll[obs] += np.log(probs[j][G[obs, j]])
    return ll


def fit_em(G: np.ndarray, u: list[np.ndarray], iters: int = 50) -> tuple[list[np.ndarray], float]:
    # start: matches agree on the top level of every field
    m = [np.linspace(0.1, 1, N_LEVELS[f]) / np.linspace(0.1, 1, N_LEVELS[f]).sum() for f in FIELDS]
    lam = 0.1
    lu = _loglik(G, u)
    for _ in range(iters):
        lm = _loglik(G, m)
        post = 1 / (1 + (1 - lam) / lam * np.exp(lu - lm))
        lam = float(np.clip(post.mean(), 1e-4, 1 - 1e-4))
        m = _level_probs(G, post)
    return m, lam


def score(G, m, u, lam) -> pd.DataFrame:
    lm, lu = _loglik(G, m), _loglik(G, u)
    weight = (lm - lu) / np.log(2)
    post = 1 / (1 + (1 - lam) / lam * np.exp(lu - lm))
    return pd.DataFrame({"weight": weight, "p_match": post})


# ---------------------------------------------------------------- cluster
def cluster(records: pd.DataFrame, pairs: pd.DataFrame, accept: np.ndarray, weight: np.ndarray) -> pd.Series:
    """Union-find over accepted pairs, strongest first, never two records from one site."""
    parent = {r: r for r in records["record_id"]}
    sites = {r: {s} for r, s in zip(records["record_id"], records["site"])}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    order = np.argsort(-weight)
    L, R = pairs["record_id_l"].values, pairs["record_id_r"].values
    for i in order:
        if not accept[i]:
            continue
        a, b = find(L[i]), find(R[i])
        if a == b or sites[a] & sites[b]:
            continue
        parent[b] = a
        sites[a] |= sites.pop(b)
    return pd.Series({r: find(r) for r in records["record_id"]}, name="cluster_id")


# ---------------------------------------------------------------- run
def link_probabilistic(records: pd.DataFrame, match_probability: float = 0.9, iters: int = 50, seed: int = 0):
    r = prepare(records)
    pairs = block(r)
    G = compare(r, pairs)
    u = estimate_u(r, seed=seed)
    m, lam = fit_em(G, u, iters)
    s = score(G, m, u, lam)
    pairs = pd.concat([pairs, s], axis=1)
    clusters = cluster(r, pairs, (s["p_match"] >= match_probability).values, s["weight"].values)
    params = pd.DataFrame([{"field": f, "level": k, "m": m[j][k], "u": u[j][k],
                            "weight": np.log2(m[j][k] / u[j][k])}
                           for j, f in enumerate(FIELDS) for k in range(N_LEVELS[f])])
    return clusters, pairs, params, lam


def link_deterministic(records: pd.DataFrame) -> pd.Series:
    r = prepare(records)
    key = r["g"] + "|" + r["f"] + "|" + r["birth_date"]
    first = r.groupby(key)["record_id"].transform("first")
    # same site conflict cannot happen for exact duplicates across sites unless twins; keep simple
    return pd.Series(first.values, index=r["record_id"].values, name="cluster_id")
