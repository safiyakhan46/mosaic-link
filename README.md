# MOSAIC-Link: rebuilding one patient's history from scattered records

[![Live demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://mosaic-demo.streamlit.app)
![tests](https://github.com/safiyakhan46/mosaic-link/actions/workflows/tests.yml/badge.svg)

**Module 1 of [MOSAIC](https://github.com/safiyakhan46/mosaic)**, my capstone on whether a patient's longitudinal history improves prediction of deterioration. This repo reconstructs that history across providers. The [live demo](https://mosaic-demo.streamlit.app) runs it interactively and also shows Module 2's prediction pilot results.

![MOSAIC capstone demo](docs/app_screenshot.png)

## The problem
A patient seen at four providers has four records, each with its own record number and its own spelling: *Mohammed Al Qahtani* at one site, *Muhammad Alqahtani* at another, with day and month swapped at a third. A clinician at any one site sees only part of the story.

MOSAIC-Link reads **FHIR R4** data, simulates this fragmentation, and reconstructs each patient with a **Fellegi–Sunter probabilistic linker built from scratch**. It then exports the linked history in MOSAIC's timeline format.

## Results
600 synthetic patients, split into 1,596 site records:

| | Site alone | Exact-match linkage | **Probabilistic linkage** |
| --- | ---: | ---: | ---: |
| Prior history visible at an emergency or inpatient visit | 40% | 67% | **99%** |
| Acute visits where less than half of history is visible | 56% | 28% | **1%** |
| Precision / recall of links | n/a | 1.00 / 0.46 | **1.00 / 0.99** |

> The [live demo](https://mosaic-demo.streamlit.app) and my portfolio quote **41%, 70% and 99.5%** for prior history visible. Those come from the demo's default of 300 synthetic patients; this table uses 600.

![History completeness](reports/figures/03_history_completeness.png)

**Robustness.** With every error rate tripled, F1 falls from 0.99 to 0.90 for probabilistic linkage and from 0.63 to 0.26 for exact matching. The cost is precision: clusters that wrongly merge two people rise from 1 to 36, which a production system would route to human review.

![Stress test](reports/figures/04_stress.png)

## How it works
| Step | File | What it does |
| --- | --- | --- |
| 1. Generate | `fhirgen.py` | Synthetic FHIR R4 Bundles in Synthea's format (schema-validated in tests), with Gulf, South Asian and English names. |
| 2. Ingest | `ingest.py` | FHIR JSON → tables. Also reads real Synthea output. |
| 3. Fragment | `fragment.py` | One record per patient per site, each with its own record number and independent errors: transliterations, nicknames, "Al" prefixes, typos, swapped day/month, moves, missing phone numbers. The true identity is stored separately. |
| 4. Link | `link.py` | Blocking on 4 keys → field comparisons (Jaro–Winkler, date-swap detection) → match weights learned without labels (EM) → clustering that never puts two records from one site in the same patient. Includes an exact-match baseline. |
| 5. Evaluate | `evaluate.py` | Precision, recall, F1, wrong merges, and **history completeness**: how much of a patient's earlier care is visible at each acute visit. |
| 6. Export | `timeline.py` | Writes the linked history in MOSAIC's timeline schema. |

![Example patient](reports/figures/05_example_patient.png)

## Run it
```bash
pip install -r requirements.txt pytest
pytest -q                  # 11 tests, including 3 headless runs of the app
python run_link.py         # full pipeline and figures (~20 s)
streamlit run app.py       # the web demo, locally
```

**With real Synthea data** (Java 17+, [Synthea release jar](https://github.com/synthetichealth/synthea/releases)):
```bash
java -jar synthea-with-dependencies.jar -p 1000 -s 42 --exporter.years_of_history=10 Massachusetts
python run_link.py --fhir output/fhir
```
Synthea's names are English-language, so transliteration variants appear only in the synthetic generator.

## Limitations
- **The error rates are simulated**, set in `config.yaml`. The stress test shows how results degrade, but real rates would need to be measured on real registration data before any claim about deployment.
- **No national ID field.** In Saudi Arabia, a national ID or Iqama number would dominate linkage wherever it is present. This project models the cases where it is missing or mistyped.
- **Small name pool.** Larger populations would produce more namesakes and more candidate pairs.
- **Precision drops at high noise.** The next step is a human-review band between two thresholds.

All data is synthetic and generated from a seed. No real patients are involved, and nothing in `data/` is committed.

## Roadmap
- [ ] Results on 1,000+ Synthea patients
- [ ] Feed the linked timeline into MOSAIC: does linkage change deterioration prediction?
- [ ] Human-review band and a short write-up

---
Safiya Salman Khan · [Portfolio](https://safiyakhan.netlify.app) · [LinkedIn](https://www.linkedin.com/in/safiya-salman-khan-573153325/)
