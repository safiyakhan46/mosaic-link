# mosaic-link — rebuilding one patient's history from scattered records

![tests](https://github.com/safiyakhan46/mosaic-link/actions/workflows/tests.yml/badge.svg)

**▶ Live MOSAIC capstone demo:** https://mosaic-demo.streamlit.app · Module 1 (this repo, interactive, synthetic patients) + Module 2 pilot results ([mosaic](https://github.com/safiyakhan46/mosaic))

![App](docs/app_screenshot.png)

A patient seen at four providers has four records, each with its own MRN and its own spelling of the name: *Mohammed Al Qahtani* at one site, *Muhammad Alqahtani* at another, with day and month swapped at a third. A clinician at any one site sees only part of the story.

**mosaic-link** reads standard **FHIR R4** data, simulates this fragmentation, and reconstructs each patient with a **from-scratch Fellegi–Sunter probabilistic linker** (EM-estimated weights). It then exports the result in the timeline schema of [MOSAIC](https://github.com/safiyakhan46/mosaic), where it will serve as MOSAIC's data-ingestion layer.

## Headline (600 synthetic patients → 1,596 site records)
| | Site alone | Exact-match linkage | **Probabilistic linkage** |
| --- | ---: | ---: | ---: |
| Prior history visible at an emergency/inpatient visit | 40% | 67% | **99%** |
| Acute visits where < half of history is visible | 56% | 28% | **1%** |
| Pairwise precision / recall | n/a | 1.00 / 0.46 | **1.00 / 0.99** |

![History completeness](reports/figures/03_history_completeness.png)
![Example](reports/figures/05_example_patient.png)

Robustness: as every error rate is multiplied ×3, F1 falls from 0.99 to 0.90 for probabilistic linkage and from 0.63 to 0.26 for exact matching. The cost is precision: false merges rise from 1 to 36 clusters, which a production system would send to human review.

![Stress](reports/figures/04_stress.png)

## Pipeline
```
FHIR R4 Bundles ──► ingest.py ──► fragment.py ───────────► link.py ─────────────────► evaluate.py
(Synthea or       patients,      one record per          normalise → block →        precision/recall,
 fhirgen.py)      encounters,    (patient, site), noisy   compare → EM weights →     history completeness,
                  labs, dx, meds demographics, MRNs       cluster (1 record/site)    stress test
                                                                    └──► timeline.py ──► MOSAIC schema
```

| Step | What it does |
| --- | --- |
| `fhirgen.py` | Synthetic FHIR R4 Bundles in Synthea's shape (validated against the R4B schema in tests). Gulf, South Asian and English names, so the linker sees transliteration variation. |
| `ingest.py` | FHIR JSON → tables. Handles `urn:uuid` and conditional `Organization?identifier=` references, digits in Synthea names, R4 and R5 `Encounter.class`. |
| `fragment.py` | Splits each patient by provider. Each site gets its own MRN and independent data-entry errors: transliteration and nicknames, typos, "Al" prefix variants, day/month swaps, moves, missing phone. Truth is stored separately. |
| `link.py` | Blocking on 4 keys; field comparison levels (Jaro–Winkler, DOB swap detection, "Al"-stripped family names); u-probabilities from random pairs, m and the match prior by EM; greedy clustering that never puts two records from one site together. Deterministic baseline included. |
| `evaluate.py` | Pairwise P/R/F1, blocking recall, fully reconstructed patients, false merges, and **history completeness**: the share of a patient's earlier encounters visible at each acute visit. |
| `timeline.py` | Exports `subject_id, hadm_id, event_time, event_type, code, value, site`, matching MOSAIC `src/timeline.py`. |

## Web demo (`app.py`)
Interactive Streamlit app. You can change the population size, data-entry noise and match threshold; inspect any reconstructed patient (each site's spelling, a ground-truth check, and the merged timeline); compare exact and probabilistic linkage; see the weights learned by EM; download the MOSAIC-format timeline; or **upload your own Synthea FHIR bundles**.
```bash
streamlit run app.py
```

### Deploy (Streamlit Community Cloud, free, about 10 minutes)
1. Push this repo to GitHub as `mosaic-link` (public).
2. Go to share.streamlit.io → sign in with GitHub → **Create app** → *Deploy a public app from GitHub*.
3. Repository `safiyakhan46/mosaic-link`, branch `main`, main file `app.py`.
4. **Advanced settings** → Python 3.12. Custom subdomain: `mosaic-demo` (if that is taken, pick another and update the link above).
5. Deploy. The first build takes 2–4 minutes. Free apps sleep after a few days without visits; the first visitor after that waits about 30 s.

## Quick start
```bash
pip install -r requirements.txt pytest
pytest -q                  # 11 tests incl. 3 headless app runs, ~40 s
python run_link.py         # generates synthetic FHIR if data/fhir is empty, ~20 s
```

### On real Synthea output
```bash
# Java 17+; synthea-with-dependencies.jar from github.com/synthetichealth/synthea/releases
java -jar synthea-with-dependencies.jar -p 1000 -s 42 --exporter.years_of_history=10 Massachusetts
python run_link.py --fhir output/fhir
```
Synthea assigns real-world-like provider organisations, so the fragmentation pattern comes from Synthea itself. Note that Synthea's names are English-language and carry no transliteration variants.

## Honest limitations
- **The noise model is mine.** Results depend on the error rates in `config.yaml`; the stress test shows how they degrade. Real error rates should be measured on real registration data before any claim about deployment.
- Small name pool: realistic namesakes appear, but less often than in a city of millions. Blocking on soundex + birth year would create far more candidates at scale.
- No national ID field. In Saudi Arabia a national ID or Iqama number would dominate linkage where present; this project models the cases where it is missing or mistyped.
- Precision at high noise is the weak point. Next steps: a review band between two thresholds, and cluster-level checks.

## Data
All data is synthetic and generated from a seed. No real patients; nothing in `data/` is committed.

## Next
- [ ] Run on 1,000+ Synthea patients and add the results.
- [ ] Feed `reports/mosaic_timeline.csv` into MOSAIC's feature builder: does linkage change deterioration prediction?
- [ ] Review band (two thresholds) and a short write-up.

Author: Safiya Salman Khan
