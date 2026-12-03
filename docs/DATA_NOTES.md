# Data notes

Measured checks of each dataset before use (`forgeguard-dataset-check` skill), and the
Phase 1A baselines. Every number below is copied from a file named next to it. Labels:
**measured** (we opened and counted), **README** (the dataset's own text), **reasoning**.

## Bosch CNC milling (checked 3 Dec 2026)

Source: github.com/boschresearch/CNC_Machining, commit `d60581d6`, data CC BY 4.0. Fetched
with `python scripts/fetch_open_data.py bosch` (git clone pinned to that commit, about 0.9 GB).

| Item | Value | How known |
|---|---|---|
| Runs (.h5 files) | 1,702: 1,632 good, 70 bad | measured |
| Machines | M01, M02, M03 | measured |
| Processes | OP00–OP14; OP13 has no bad runs | measured |
| Periods | Feb 2019 – Aug 2021 (6 periods; not every machine has every period) | measured |
| Bad runs by period | 2019: 53; 2020: 0; 2021: 17 | measured |
| Samples per run | 26,793 – 317,440 (2 kHz, 3 axes) | measured |
| Sampling rate | 2 kHz | README |

What it means: no bad runs exist in 2020, and only 17 in 2021, so the test set for a
time-period split is small. With 17 bad runs, one run changes recall by about 6 points;
the seed CI below does not include this sampling error.

### Baseline (results/bosch_baseline/summary.json)

Split by time period: fit on good runs from Feb and Aug 2019; test on 840 runs from 2020–2021,
17 bad (base rate 0.0202). Features per (machine, process) are scaled with training good runs.
Threshold: 95th percentile of **held-out** 2019 good scores (fit on one 2019 period, score the
other), so 5% false alarms on good runs is the budget. Final detector fit on all 2019 good
runs. Five seeds; mean ± 95% CI half-width (robust z has no randomness, so its CI is 0).
Raw data tied by `dataset_fingerprint` (SHA-256 over every .h5 file) in each results JSON.

| Detector | AUPRC | Bad runs caught | False alarm rate on test good runs | Shuffled-label AUPRC | 3-feature sensitivity AUPRC |
|---|---|---|---|---|---|
| Robust z | 0.2204 | 0.5882 | 0.0595 | 0.0291 ± 0.0098 | 0.3118 ± 0.0343 |
| ECOD | control failed: no numbers reported | | | | |
| Isolation Forest | 0.0898 ± 0.0163 | 0.5294 | 0.2066 ± 0.0218 | 0.0285 ± 0.0119 | 0.2063 ± 0.0255 |

Fields: `summary.<detector>.auprc`, `.recall_at_threshold`, `.fpr_at_threshold`,
`.control_auprc_shuffled_labels`, `.sensitivity_planted_3feat_auprc`. ECOD:
`ecod_control_failed.json` (`reason`: planted outliers ranked with AUPRC 0.886 < 0.9).

**Findings (pipeline-level, not RQ results):**

- With a held-out threshold, robust z stays near the budget overall (0.0595), but not in every
  period: `robust_z_seed0.json` `per_test_period.*.fpr_at_threshold` gives Feb 2020 0.0331,
  Aug 2020 0.2727, Feb 2021 0.0352, Aug 2021 0.009. Isolation Forest is over budget in every
  period (seed 0: 0.2022, 0.4444, 0.129, 0.1532). So drift between periods is real, and worst
  in Aug 2020, but smaller than the first run suggested (see the correction below).
- ECOD failed the gross-outlier gate. Reasoning: ECOD scores by empirical tail probability,
  which stops growing once a value is outside the training range; good runs from the held-out
  2019 period are already outside that range in many features, so they tie with the planted
  rows. Its threshold would not mean anything under period shift.
- The 3-feature sensitivity numbers (0.21–0.31) show that a gross change in only 3 of 21
  features is often not ranked above normal runs from another period.

**Correction (3 Dec 2026).** The first run (commit `033848a`) set the threshold on the same
good runs the detector was fitted on, which biases it low. It reported false alarm rates of
0.5298 (robust z), 0.1616 (ECOD) and 0.5349 (Isolation Forest) and called it all drift. For robust z
and Isolation Forest most of that was the calibration bias. Those numbers are withdrawn.

## Polito resistance spot welding (checked 3 Dec 2026)

Source: github.com/smartdatapolito/resistance_spot_welding_dataset, CC BY-NC 4.0
(research use only). SHA-256 of the four CSVs in `data/raw/polito/SHA256SUMS` and in each
results JSON (`dataset_sha256`).

| Item | Value | How known |
|---|---|---|
| Welds | 1,976; 79 faulty (positive rate 0.0400) | measured |
| Car bodies | 28; sizes from 1 to 138 welds | measured |
| Welding spots | 158 | measured |
| Curves | current, voltage, force; 1,000 samples each; no empty cells | measured |
| All-zero force curves | 284 welds, 8 of them faulty | measured |
| Car body 25 | 5 welds, all faulty | measured |
| Dates | 16 Jun 2022 – 13 Mar 2024 (20 distinct dates) | measured |

Cleaning rules: treat all-zero force curves as **missing**, not zero (force features set to
missing and filled with the training median); split by car body, never by weld.

### Baseline (results/polito_baseline/summary.json)

Five folds by car body (a different car-body partition per seed); detectors fit on the
training folds' good welds; 18 curve features. Threshold: 95th percentile of **held-out**
training good scores (4 inner folds by car body inside the training folds). Base rate 0.0400.

| Detector | AUPRC | Faulty welds caught | False alarm rate | Shuffled-label AUPRC | 3-feature sensitivity AUPRC |
|---|---|---|---|---|---|
| Robust z | 0.0643 ± 0.0032 | 0.0152 ± 0.0131 | 0.0186 ± 0.0083 | 0.0396 ± 0.0028 | 0.1542 ± 0.0165 |
| ECOD | 0.0652 ± 0.0003 | 0.1266 | 0.0508 ± 0.0011 | 0.0428 ± 0.0086 | 0.2224 ± 0.009 |
| Isolation Forest | 0.0676 ± 0.0018 | 0.1013 ± 0.0111 | 0.0441 ± 0.0038 | 0.0417 ± 0.007 | 0.2628 ± 0.009 |

All three passed the gross-outlier gate (`control_planted_auprc_min` 1.0, 1.0, 0.9831 ± 0.0135).

**Findings:**

- With held-out calibration the false alarm rates sit at or under the 5% budget (ECOD 0.0508,
  Isolation Forest 0.0441), so car bodies do not shift the welds the way periods shift Bosch.
- Unsupervised detectors on curve summary statistics are only a little above chance (AUPRC
  about 0.065 against 0.040). Even a gross change in 3 of 18 features is found only at AUPRC
  0.15–0.26, so these detectors cannot be expected to see subtle weld faults. Next to try
  (reasoning): curve shape features (time to peak force, current plateau length), or a
  supervised model across car bodies, since 79 labelled faults exist.
- Robust z is weak here partly because `force_max` is quantised: 74% of good welds share one
  value (measured), so its spread is one quantisation step and ordinary welds get large z.

An earlier version of this run fed the 0/1 `force_missing` flag to the detectors. Its zero
spread made every missing-force weld an extreme outlier and robust z caught no faults at all.
The flag is now kept out of the detector inputs; that first run was discarded.

## The planted-outlier control (how it changed, 3 Dec 2026)

Every run now plants outliers among held-out good runs or welds and stops a detector whose
planted rows are not ranked on top (AUPRC < 0.9). It was changed twice the same day. Each
change was found from training data only (the control never sees test rows), but test numbers
from earlier runs had already been seen. The control does not change any threshold or test
score; it only decides which detectors are reported:

1. First version: +8 IQR on 3 random features. All three detectors failed on Polito even on
   their own fit rows, so it measured detector sensitivity, not the pipeline. That number is
   now recorded as `sensitivity_planted_3feat_auprc` and is not a gate.
2. Second version: +8 IQR on every feature. On Bosch it moved negative outliers towards the
   median, and good runs with tails beyond 8 IQR outranked the planted rows.
3. Now: planted values lie outside the range of every held-out normal row in every feature.
   A scorer that ignores its input rows, or returns constants, still fails it
   (`tests/test_eval_helpers.py`), and the old version fails the heavy-tail test there.

## HAI 21.03 (checked 2 Dec 2026)

See the README smoke-run table (`results/hai_baseline/summary.json`). Attacks only, no faults.

## Still to check

- Car body-shop welding-gun data (Wang et al. 2024), Zenodo 7655193: needs a browser download.
- Faramondi water HIL: needs a free IEEE login.
- ATT&CK for ICS STIX data: next in the plan.
