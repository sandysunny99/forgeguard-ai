# Data notes

Measured checks of each dataset before use (`forgeguard-dataset-check` skill), and the
Phase 1A baselines. Every number below is copied from a file named next to it. Labels:
**measured** (we opened and counted), **README** (the dataset's own text), **reasoning**.

## Bosch CNC milling (checked 3 Dec 2026)

Source: github.com/boschresearch/CNC_Machining, commit `d60581d6`, data CC BY 4.0. Fetched
with `python scripts/fetch_open_data.py bosch` (git clone, about 0.9 GB).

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
Threshold: 95th percentile of training good scores, so about 5% false alarms is the budget.
Five seeds; mean ± 95% CI half-width.

| Detector | AUPRC | Bad runs caught | False alarm rate on test good runs | Shuffled-label control AUPRC |
|---|---|---|---|---|
| Robust z | 0.2204 (seed-independent) | 0.8824 | 0.5298 | 0.0370 ± 0.0447 |
| ECOD | 0.0974 (seed-independent) | 0.3529 | 0.1616 | 0.0310 ± 0.0281 |
| Isolation Forest | 0.0898 ± 0.0163 | 0.8235 | 0.5349 ± 0.0059 | 0.0278 ± 0.0186 |

Fields: `summary.<detector>.auprc`, `.recall_at_threshold`, `.fpr_at_threshold`,
`.control_auprc_shuffled_labels`.

**Finding (pipeline-level, not an RQ result):** the false alarm rate on later good runs is
far above the 5% budget set on 2019 data (ECOD per period, `ecod_seed0.json`
`per_test_period.*.fpr_at_threshold`: Feb 2020 0.25, Aug 2020 0.535, Feb 2021 0.22,
Aug 2021 0.315). The machines' normal behaviour drifts between periods, so a threshold fixed
once does not hold. This matches the HAI smoke run and problem-statement gap G5, and it is the
case for the ADWIN drift watch (`detect/drift.py`) and per-period recalibration.

## Polito resistance spot welding (checked 3 Dec 2026)

Source: github.com/smartdatapolito/resistance_spot_welding_dataset, CC BY-NC 4.0
(research use only). SHA-256 of the four CSVs in `data/raw/polito/SHA256SUMS`.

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
training folds' good welds; 18 curve features; threshold at the 95th percentile of training
good scores. Base rate 0.0400.

| Detector | AUPRC | Faulty welds caught | False alarm rate | Shuffled-label control AUPRC |
|---|---|---|---|---|
| Robust z | 0.0643 ± 0.0032 | 0.0253 | 0.0279 | 0.0429 ± 0.0058 |
| ECOD | 0.0652 ± 0.0003 | 0.1266 | 0.0508 ± 0.0011 | 0.0465 ± 0.0049 |
| Isolation Forest | 0.0676 ± 0.0018 | 0.1241 ± 0.0070 | 0.0577 ± 0.0014 | 0.0470 ± 0.0066 |

**Finding:** unsupervised detectors on curve summary statistics are only a little above chance
(AUPRC about 0.065 against 0.040). Weld quality faults do not show up as outliers in these
features. Next to try (reasoning): shape features of the curves (time to peak force, current
plateau length), or a supervised model trained across car bodies, since 79 labelled faults exist.

An earlier version of this run fed the 0/1 `force_missing` flag to the detectors. Its zero
spread made every missing-force weld an extreme outlier and robust z caught no faults at all.
The flag is now kept out of the detector inputs; that first run was discarded.

## HAI 21.03 (checked 2 Dec 2026)

See the README smoke-run table (`results/hai_baseline/summary.json`). Attacks only, no faults.

## Still to check

- Car body-shop welding-gun data (Wang et al. 2024), Zenodo 7655193: needs a browser download.
- Faramondi water HIL: needs a free IEEE login.
- ATT&CK for ICS STIX data: next in the plan.
