"""Simulate real-world fragmentation of one patient's care across provider sites.

Each (patient, site) pair becomes a separate local record with its own MRN and its own
independently entered demographics: transliteration and nickname variants, typos,
swapped day/month, moved house, missing phone. The true patient id is kept only in a
separate ground-truth table, which is used for evaluation and never by the linker.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

GIVEN_VARIANTS = {
    "Mohammed": ["Muhammad", "Mohamed", "Mohammad", "Muhammed"], "Abdulrahman": ["Abdul Rahman", "Abdelrahman", "Abdurrahman"],
    "Abdullah": ["Abdallah", "Abdulla"], "Omar": ["Umar"], "Yousef": ["Yusuf", "Youssef", "Yousif"], "Ahmed": ["Ahmad"],
    "Ibrahim": ["Ebrahim"], "Khalid": ["Khaled"], "Faisal": ["Faysal"], "Hassan": ["Hasan"], "Hamza": ["Hamzah"],
    "Fatimah": ["Fatima", "Fatma"], "Aisha": ["Aysha", "Ayesha"], "Ayesha": ["Aisha", "Aysha"], "Noura": ["Nora", "Nourah"],
    "Maryam": ["Mariam", "Mariyam"], "Hessa": ["Hissah", "Hesa"], "Zainab": ["Zaynab", "Zeinab"], "Safiya": ["Safiyah", "Safia"],
    "Layla": ["Laila", "Leila"], "Reem": ["Rim"], "Amal": ["Amaal"], "William": ["Bill", "Will"], "Robert": ["Bob", "Rob"],
    "James": ["Jim"], "Daniel": ["Dan"], "Elizabeth": ["Liz", "Beth"], "Katherine": ["Kate", "Catherine", "Kathryn"],
    "Margaret": ["Maggie", "Peggy"],
}
FAMILY_VARIANTS = {"Siddiqui": ["Siddiqi"], "Hussain": ["Hussein", "Husain"], "Sheikh": ["Shaikh"],
                   "Qureshi": ["Qurashi"], "Rahman": ["Rehman"], "Farooqui": ["Faruqi"], "Abdullah": ["Abdalla"]}


def _typo(s: str, rng) -> str:
    if len(s) < 3:
        return s
    i = int(rng.integers(1, len(s) - 1))
    op = rng.integers(4)
    letters = "aeiounrstlhmdk"
    if op == 0:
        return s[:i] + rng.choice(list(letters)) + s[i + 1:]          # substitute
    if op == 1:
        return s[:i] + s[i + 1:]                                       # delete
    if op == 2:
        return s[:i - 1] + s[i] + s[i - 1] + s[i + 1:]                 # transpose
    return s[:i] + rng.choice(list(letters)) + s[i:]                   # insert


def _family_variant(f: str, rng) -> str:
    if f.startswith("Al "):
        stem = f[3:]
        return str(rng.choice([f"Al{stem.lower()}", f"Al-{stem}", stem, f"El {stem}"]))
    return str(rng.choice(FAMILY_VARIANTS[f])) if f in FAMILY_VARIANTS else f


def _dob(d: str, cfg, rng) -> str:
    y, m, day = (int(x) for x in d.split("-"))
    if rng.random() < cfg["p_dob_swap"] and day <= 12 and day != m:
        m, day = day, m
    if rng.random() < cfg["p_dob_year_typo"]:
        y += int(rng.choice([-1, 1]))
    return f"{y:04d}-{m:02d}-{day:02d}"


def fragment(tables: dict[str, pd.DataFrame], cfg: dict) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(cfg.get("seed", 7))
    pats = tables["patients"].set_index("patient_id")
    encs = tables["encounters"]
    sites = encs[["patient_id", "org"]].drop_duplicates().sort_values(["patient_id", "org"])

    rows, used = [], set()
    for pid, org in sites.itertuples(index=False):
        p = pats.loc[pid]
        while (mrn := f"{org}:{int(rng.integers(10**6, 10**7))}") in used:
            pass
        used.add(mrn)
        given, family = str(p["given"]), str(p["family"])
        if rng.random() < cfg["p_given_variant"] and given in GIVEN_VARIANTS:
            given = str(rng.choice(GIVEN_VARIANTS[given]))
        if rng.random() < cfg["p_given_typo"]:
            given = _typo(given, rng)
        if rng.random() < cfg["p_family_variant"]:
            family = _family_variant(family, rng)
        if rng.random() < cfg["p_family_typo"]:
            family = _typo(family, rng)
        postcode = p["postcode"]
        if rng.random() < cfg["p_postcode_change"]:
            postcode = f"1{rng.integers(1000, 4999)}"
        phone = p["phone"]
        if rng.random() < cfg["p_phone_change"]:
            phone = f"+9665{rng.integers(10**7, 10**8)}"
        if rng.random() < cfg["p_phone_missing"]:
            phone = None
        rows.append({"record_id": mrn, "site": org, "patient_id": pid, "given": given, "family": family,
                     "birth_date": _dob(p["birth_date"], cfg, rng),
                     "sex": None if rng.random() < cfg["p_sex_missing"] else p["sex"],
                     "postcode": postcode, "phone": phone})
    rec = pd.DataFrame(rows)
    truth = rec[["record_id", "patient_id"]].copy()
    key = rec[["record_id", "patient_id", "site"]].rename(columns={"site": "org"})
    encs_r = encs.merge(key, on=["patient_id", "org"]).drop(columns="patient_id")
    evts_r = tables["events"].merge(key, on=["patient_id", "org"]).drop(columns="patient_id")
    return {"records": rec.drop(columns="patient_id"), "truth": truth,
            "encounters": encs_r, "events": evts_r}
