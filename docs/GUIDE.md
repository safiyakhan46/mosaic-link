# Guide — understand it, run it, explain it

## The idea in one paragraph
Fellegi–Sunter asks, for every field, two questions: how often do records of the **same** person agree on this field (*m*), and how often do records of **different** people agree by chance (*u*)? Agreeing on a rare value is strong evidence (agreeing on phone number: m ≈ 0.72, u ≈ 0.002, so +8.5 bits). Agreeing on a common value is weak (sex: +1 bit). Disagreeing counts against the match. Add the bits across fields and you get a match weight. Our *u* comes from random pairs, which are almost never matches. *m* comes from EM: guess which pairs match, re-estimate *m*, repeat. No labels are needed, which is the point: real hospitals have no labels either.

## Read the outputs (`reports/summary.md`)
- **Linkage quality.** Precision means wrongly merged people, which is dangerous because it puts someone else's history in a chart. Recall means missed links, which leaves history invisible. `blocking_recall` is the ceiling: links never compared can never be found.
- **History completeness.** At each emergency or inpatient visit, what share of the patient's earlier visits (at any site) can be seen? `wrong_history_events` counts visits from another person that leaked in through false merges.
- **FS parameters.** Check that they make sense: m > u on agreement levels, and disagreement weights negative.
- **Stress test.** All error rates multiplied by 0.5 to 3. Expect graceful degradation for the probabilistic linker, and collapse for exact matching.

## Exercises that build the skill (each under an hour)
1. Set `match_probability` to 0.5 and 0.99 and re-run. Plot precision against recall. Where would a hospital set it?
2. Remove the `phone` field from `FIELDS` and the comparisons. How much does recall drop?
3. Add a `national_id` field with a 2% typo rate to `fragment.py`, and watch it dominate the weights.
4. Run on real Synthea output (see README) and compare sites per patient with the synthetic data.

## How to explain it (interviews, SOP, LinkedIn)
- "I built a probabilistic record linker from scratch (Fellegi–Sunter with EM, blocking, and a one-record-per-site clustering constraint) on FHIR R4 data."
- "The clinical framing is history completeness: one site saw 40% of a patient's prior encounters at acute visits; linkage restored 99%, while exact matching reached 67%."
- "I stress-tested it: at three times the error rate F1 stays at 0.90, but false merges rise, so I'd add a human-review band before deployment."
- "It handles Gulf naming realities: transliteration (Mohammed/Muhammad), 'Al' prefixes, and day/month swaps between date formats."

## Read up (about 2 hours)
- Fellegi & Sunter (1969), *A Theory for Record Linkage*, JASA: the original, sections 1–3.
- Splink documentation, "Fellegi-Sunter model" and "Expectation maximisation" topic guides: the same model, explained visually.
- HL7 FHIR R4: the Patient, Encounter and Observation resource pages.
