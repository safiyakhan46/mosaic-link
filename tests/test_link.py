"""Fragmentation keeps truth separate; the linker behaves sensibly; end-to-end quality."""
import pandas as pd

from mlink.evaluate import history_completeness, linkage_metrics
from mlink.fragment import fragment
from mlink.link import link_deterministic, link_probabilistic
from mlink.timeline import to_mosaic_timeline


def test_fragment_hides_truth(tables, cfg):
    F = fragment(tables, cfg["fragment"])
    assert "patient_id" not in F["records"].columns
    assert "patient_id" not in F["encounters"].columns and "patient_id" not in F["events"].columns
    n_sites = tables["encounters"][["patient_id", "org"]].drop_duplicates().shape[0]
    assert len(F["records"]) == len(F["truth"]) == n_sites
    assert len(F["encounters"]) == len(tables["encounters"])     # nothing lost or duplicated


def _rec(rid, site, given, family, dob, sex="female", pc="11111", phone="+966500000001"):
    return dict(record_id=rid, site=site, given=given, family=family, birth_date=dob, sex=sex,
                postcode=pc, phone=phone)


def test_linker_on_handmade_cases():
    rows = [_rec("A:1", "A", "Fatimah", "Al Qahtani", "1980-03-07"),
            _rec("B:1", "B", "Fatima", "Alqahtani", "1980-07-03"),            # variant + day/month swap
            _rec("C:1", "C", "Fatimah", "Al Qahtani", "1992-11-20", pc="13333", phone="+966599999999")]  # namesake
    for i in range(300):   # background population so u-probabilities are meaningful
        rows.append(_rec(f"{'ABC'[i % 3]}:{i + 10}", "ABC"[i % 3], f"Person{chr(97 + i % 26)}{i}",
                         f"Family{i // 3}", f"19{50 + i % 40}-0{1 + i % 9}-1{i % 9}",
                         pc=f"1{2000 + i}", phone=f"+9665{10**7 + i}"))
    clusters, *_ = link_probabilistic(pd.DataFrame(rows))
    assert clusters["A:1"] == clusters["B:1"]
    assert clusters["A:1"] != clusters["C:1"]


def test_no_cluster_holds_two_records_from_one_site(tables, cfg):
    F = fragment(tables, cfg["fragment"])
    clusters, *_ = link_probabilistic(F["records"])
    site = F["records"].set_index("record_id")["site"]
    per = pd.DataFrame({"c": clusters, "s": site.loc[clusters.index]})
    assert not per.duplicated(["c", "s"]).any()


def test_end_to_end_quality(tables, cfg):
    F = fragment(tables, cfg["fragment"])
    prob, pairs, *_ = link_probabilistic(F["records"])
    det = link_deterministic(F["records"])
    mp, md = linkage_metrics(prob, F["truth"], pairs), linkage_metrics(det, F["truth"])
    assert mp["f1"] > 0.9 and mp["precision"] > 0.95
    assert mp["recall"] > md["recall"]
    site_only = pd.Series(F["records"]["record_id"].values, index=F["records"]["record_id"].values)
    c = history_completeness(F["encounters"], F["truth"], {"site": site_only, "prob": prob})
    m = c.groupby("view")["completeness"].mean()
    assert m["prob"] > m["site"]


def test_timeline_matches_mosaic_schema(tables, cfg):
    F = fragment(tables, cfg["fragment"])
    prob, *_ = link_probabilistic(F["records"])
    tl = to_mosaic_timeline(F["encounters"], F["events"], prob)
    assert list(tl.columns[:6]) == ["subject_id", "hadm_id", "event_time", "event_type", "code", "value"]
    assert tl["subject_id"].notna().all()
    assert tl["event_time"].is_monotonic_increasing or tl.groupby("subject_id")["event_time"].apply(
        lambda s: s.is_monotonic_increasing).all()
