# mosaic-link results (auto-generated)

Source: `data/fhir` · 600 patients → 1596 site records (2.66 per patient) · 2112 candidate pairs after blocking · EM match prior λ = 0.858

## Linkage quality
| method                                 |   precision |   recall |    f1 |   true_pairs |   predicted_pairs |   patients_fully_reconstructed |   multi_site_patients_fully_reconstructed |   clusters_merging_two_people |   blocking_recall |   candidate_pairs |
|:---------------------------------------|------------:|---------:|------:|-------------:|------------------:|-------------------------------:|------------------------------------------:|------------------------------:|------------------:|------------------:|
| probabilistic (Fellegi-Sunter + EM)    |       0.999 |    0.987 | 0.993 |         1594 |              1575 |                          0.98  |                                     0.978 |                             1 |             0.979 |              2112 |
| deterministic (exact given+family+DOB) |       1     |    0.463 | 0.633 |         1594 |               738 |                          0.413 |                                     0.347 |                             0 |           nan     |               nan |

## History completeness at emergency/inpatient encounters
| view          |   acute_encounters |   mean_completeness |   share_complete |   share_under_half |   wrong_history_events |
|:--------------|-------------------:|--------------------:|-----------------:|-------------------:|-----------------------:|
| site_only     |               1032 |               0.404 |            0.169 |              0.563 |                      0 |
| deterministic |               1032 |               0.671 |            0.463 |              0.277 |                      0 |
| probabilistic |               1032 |               0.991 |            0.983 |              0.006 |                      8 |

## Fellegi-Sunter parameters (learned)
| field    |   level |     m |     u |   weight |
|:---------|--------:|------:|------:|---------:|
| given    |       0 | 0.213 | 0.973 |   -2.189 |
| given    |       1 | 0.262 | 0.009 |    4.788 |
| given    |       2 | 0.524 | 0.018 |    4.871 |
| family   |       0 | 0.032 | 0.967 |   -4.915 |
| family   |       1 | 0.118 | 0.006 |    4.243 |
| family   |       2 | 0.85  | 0.027 |    4.97  |
| dob      |       0 | 0.086 | 0.993 |   -3.524 |
| dob      |       1 | 0.091 | 0.005 |    4.121 |
| dob      |       2 | 0.822 | 0.002 |    8.827 |
| sex      |       0 | 0.018 | 0.495 |   -4.752 |
| sex      |       1 | 0.982 | 0.505 |    0.96  |
| postcode |       0 | 0.442 | 0.999 |   -1.176 |
| postcode |       1 | 0.558 | 0.001 |    8.803 |
| phone    |       0 | 0.283 | 0.998 |   -1.819 |
| phone    |       1 | 0.717 | 0.002 |    8.515 |

## Stress test (all noise rates × multiplier)
|   noise_multiplier | method        |   precision |   recall |    f1 |   clusters_merging_two_people |
|-------------------:|:--------------|------------:|---------:|------:|------------------------------:|
|                0.5 | probabilistic |       1     |    0.998 | 0.999 |                             0 |
|                0.5 | deterministic |       1     |    0.656 | 0.792 |                             0 |
|                1   | probabilistic |       0.999 |    0.987 | 0.993 |                             1 |
|                1   | deterministic |       1     |    0.463 | 0.633 |                             0 |
|                1.5 | probabilistic |       0.964 |    0.971 | 0.967 |                            14 |
|                1.5 | deterministic |       1     |    0.354 | 0.523 |                             0 |
|                2   | probabilistic |       0.953 |    0.938 | 0.945 |                            23 |
|                2   | deterministic |       1     |    0.238 | 0.385 |                             0 |
|                3   | probabilistic |       0.924 |    0.877 | 0.9   |                            36 |
|                3   | deterministic |       1     |    0.151 | 0.262 |                             0 |