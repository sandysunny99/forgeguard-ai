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

Split by time period: train on 2019 runs; test on 840 runs from 2020–2021, 17 bad (base rate
0.0202). Inside every (machine, process, 2019 period) group the last 25% of good runs by file
order are calibration runs (174) and the rest are fit runs (635). Features per (machine,
process) are scaled with the fit runs. The detector is fit on the fit runs; the threshold is the
95th percentile of its scores on the calibration runs; the same model scores the test runs. So
5% false alarms per good run is the budget. Five seeds; mean ± 95% CI half-width (robust z and
ECOD have no randomness, so their CI is 0). Raw data tied by `dataset_fingerprint` (SHA-256
over every .h5 file) in each results JSON.

| Detector | AUPRC | Bad runs caught | False alarm rate on test good runs | Shuffled-label AUPRC | 3-feature sensitivity AUPRC |
|---|---|---|---|---|---|
| Robust z | 0.1827 | 0.8235 | 0.2163 | 0.0246 ± 0.0079 | 0.3471 ± 0.0229 |
| ECOD | 0.0835 | 0.7647 | 0.3815 | 0.0266 ± 0.0116 | 0.2667 ± 0.049 |
| Isolation Forest | 0.0893 ± 0.012 | 0.7059 | 0.3981 ± 0.0175 | 0.0268 ± 0.0118 | 0.4057 ± 0.0826 |

Fields: `summary.<detector>.auprc`, `.recall_at_threshold`, `.fpr_at_threshold`,
`.control_auprc_shuffled_labels`, `.sensitivity_planted_3feat_auprc`. All three passed the
end-to-end control (`control_planted_auprc` 1.0).

**Findings (pipeline-level, not RQ results):**

- A threshold calibrated on 2019 good runs gives 0.22–0.40 false alarms on 2020–21 good runs,
  against a 5% budget. It is worst in Aug 2020 (seed 0, `per_test_period.*.fpr_at_threshold`:
  robust z Feb 2020 0.2684, Aug 2020 0.4747, Feb 2021 0.1261, Aug 2021 0.1351; Isolation Forest
  0.4118, 0.5556, 0.3431, 0.3423). Normal behaviour drifts between periods; this is the case
  for per-period recalibration and the ADWIN drift watch (next in the plan).
- Reasoning, not measured: calibrating on runs from a different period than the fit runs would
  absorb part of this shift; that is the per-period recalibration task, done with one model.
- Robust z ranks best (AUPRC 0.1827 against 0.0202). A gross change in only 3 of 21 features
  is found at AUPRC 0.27–0.41, so small faults on few features will be missed.

**Corrections (3 Dec 2026).** Withdrawn numbers, in order:

1. Commit `033848a` set the threshold on the rows the detector was fitted on (biased low) and
   reported false alarm rates 0.5298, 0.1616, 0.5349 (robust z, ECOD, Isolation Forest).
2. Commit `07ced17` calibrated on the left-out 2019 period but then applied that threshold to a
   final model fitted on all 2019 runs with different scaling, and it used pyod's ECOD, whose
   score for a row depends on the other rows scored with it. Its numbers (robust z 0.0595, IF
   0.2066; ECOD control failed) are withdrawn.
3. A time-ordered split (fit Feb 2019, calibrate Aug 2019) was run once: Feb 2019 has no M03
   runs and at most 5 good runs per process, so robust z and Isolation Forest failed the
   control. Replaced by the per-group split above; no numbers from it are reported.

### Per-period recalibration (results/bosch_recalibration/summary.json, plan task 1A.6)

Same 2019 model and fixed threshold as the baseline above. In each (machine, test period)
group a random 20% of runs (at least 5; 172 runs; a new sample per seed) are used **without
labels** to reset the threshold, and are never scored; the other 668 runs are scored by every
variant (13–16 bad runs depending on the seed, `protocol.n_bad_scored` in each seed file).
1–4 of the recalibration runs are bad, unknown to the method. A random sample stands in for
"the first runs after a change": no label-free time order exists inside a period (see the
correction below). Five seeds, mean ± 95% CI.

| Detector | Variant | AUPRC | Bad runs caught | False alarm rate on scored good runs |
|---|---|---|---|---|
| Robust z | fixed 2019 threshold | 0.1934 ± 0.0427 | 0.8245 ± 0.0557 | 0.2189 ± 0.0081 |
| Robust z | per-period threshold | 0.3636 ± 0.0594 | 0.7168 ± 0.1696 | 0.0755 ± 0.0267 |
| ECOD | fixed 2019 threshold | 0.0809 ± 0.0211 | 0.7515 ± 0.0597 | 0.3779 ± 0.0115 |
| ECOD | per-period threshold | 0.3719 ± 0.1924 | 0.6753 ± 0.1577 | 0.0856 ± 0.0318 |
| Isolation Forest | control failed: no numbers reported | | | |

Fields: `summary.<detector>.<variant>_auprc`, `_recall_at_threshold`, `_fpr_at_threshold`
(variant `fixed` or `threshold`). Isolation Forest: `isolation_forest_control_failed.json`
(`reason`: seed 1, variant threshold, AUPRC 0.863 < 0.9).

**Findings (plan task, not an RQ result):**

- Resetting the threshold per machine and period from a sample of unlabelled runs cuts false
  alarms about three times (robust z 0.2189 to 0.0755) to four times (ECOD 0.3779 to 0.0856)
  and roughly doubles to quadruples AUPRC. Recall falls somewhat (robust z 0.8245 to 0.7168,
  ECOD 0.7515 to 0.6753, wide CIs: 13–16 bad runs). Still above the 5% budget. ECOD per period
  (seed 0, `per_test_period.threshold.*.fpr_at_threshold`): Feb 2020 0.106, Aug 2020 0.0897,
  Feb 2021 0.0517, Aug 2021 0.093, against 0.4009, 0.5641, 0.3358, 0.3372 with the fixed one.
- The `rescale` variant is in the results files but is **not a fair test**: the same runs set
  both the scaling and the threshold, so its threshold is biased low. Fix before use: separate
  runs for scaling and threshold.
- What the controls show: the planted control shows the scoring path reacts to gross outliers
  under each variant; it does not test the recalibration logic. That logic (thresholds come only
  from recalibration runs; no run both recalibrates and is scored) is checked by
  `tests/test_recalibrate.py` and by `check_disjoint` in every run. The planted control is
  compared with the 2019 calibration good runs; comparing with scored 2020–21 good runs failed
  for every detector (drifted good runs outrank planted rows after per-group scaling), so that
  comparison is kept as `info_planted_vs_test_good_auprc`, not a gate.

**Correction (4 Dec 2026, after a code review).** The first version took "the first 20% of runs
by file order". The file path sorts by operation and then by the `bad/` and `good/` folder,
and bad runs are numbered separately, so that sample covered only a few operations and was
chosen partly by label. Its numbers (robust z 0.2156 to 0.1055, ECOD 0.393 to 0.0703) are
withdrawn.

### ADWIN drift watch on scores (results/bosch_drift/summary.json, plan task 1A.8)

Per machine, every run not used to fit the 2019 model (2019 calibration runs and all 2020–21
runs), periods in time order and runs in a random order inside each period (seeded; no
label-free time order exists inside a period); ADWIN (delta 0.002) on log(1 + score). A period
start is hit if a detection falls in the next 50 runs (or before the next period starts).
13 period starts over the three machines. Five seeds, mean ± 95% CI.

| Detector | Period starts hit | Median delay (runs) | False detections |
|---|---|---|---|
| Robust z | 0.1077 ± 0.0523 | 38.2 ± 7.0447 | 1.2 ± 0.5552 |
| ECOD | 0 of 13 | n/a | 1.0 |
| Isolation Forest | 0 of 13 | n/a | 0 |

Fields: `summary.<detector>.hit_rate`, `.median_delay_runs`, `.n_false`, `.n_boundaries`.

**Finding (plan task, not an RQ result):** a score-based drift watch does not find the period
changes here, although the recalibration result shows the score level does shift between
periods. Scores vary too much from run to run for ADWIN at delta 0.002 on streams of about 300
runs. Delta was fixed before the run and not tuned afterwards. What to do (reasoning): trigger
recalibration from known events (maintenance, tool change, the start of a period) and keep
ADWIN as a backstop. The first version ordered runs by file path (operation, then bad runs
first); its numbers are withdrawn.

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

Five folds by car body (a different car-body partition per seed). Inside each outer training
part, car bodies are split 3:1: the detector is fit on good welds of the 3/4, the threshold is
the 95th percentile of its scores on good welds of the other 1/4, and the same model scores the
test fold. 18 curve features. Base rate 0.0400.

| Detector | AUPRC | Faulty welds caught | False alarm rate | Shuffled-label AUPRC | 3-feature sensitivity AUPRC |
|---|---|---|---|---|---|
| Robust z | 0.0629 ± 0.002 | 0.0253 | 0.0277 ± 0.0006 | 0.0427 ± 0.0067 | 0.1302 ± 0.037 |
| ECOD | 0.0658 ± 0.002 | 0.1241 ± 0.007 | 0.0513 ± 0.0049 | 0.0449 ± 0.0076 | 0.2492 ± 0.0447 |
| Isolation Forest | 0.0684 ± 0.0014 | 0.1038 ± 0.0514 | 0.0546 ± 0.017 | 0.0452 ± 0.0044 | 0.2486 ± 0.0425 |

All three passed the end-to-end control (`control_planted_auprc_min` 1.0, 1.0, 0.9966 ± 0.0041).

**Findings:**

- False alarm rates are close to the 5% budget (ECOD 0.0513, Isolation Forest 0.0546, slightly
  above; robust z 0.0277 below), so car bodies do not shift the welds the way periods shift Bosch.
- Unsupervised detectors on curve summary statistics are only a little above chance (AUPRC
  about 0.065 against 0.040). Even a gross change in 3 of 18 features is found only at AUPRC
  0.13–0.25, so these detectors cannot be expected to see subtle weld faults. Next to try
  (reasoning): curve shape features (time to peak force, current plateau length), or a
  supervised model across car bodies, since 79 labelled faults exist.
- Robust z is weakest partly because `force_max` is quantised: 74% of good welds share one value
  (measured), so its spread is one quantisation step and ordinary welds get large z.

Earlier versions: the first fed the 0/1 `force_missing` flag to the detectors (robust z caught
no faults; discarded). Commits `033848a` and `07ced17` used biased or mismatched thresholds and
pyod's batch-dependent ECOD; their Polito numbers are withdrawn.

### Shape features and supervised models (results/polito_supervised/summary.json, plan task 1A.7)

Same car-body splits and split calibration as the baseline (threshold = 95th percentile of
calibration good-weld scores, same model scores the test fold). "summary" = the 18 curve
statistics; "summary+shape" adds 33 shape features (timing, plateau, thirds, roughness per
curve on its active part, |x| >= 2% of peak; dynamic resistance where current >= 10% of its
peak: mean, time of peak, drop). Supervised models are trained on the fit part's labels.
Base rate 0.0400. Five seeds, mean ± 95% CI.

| Model | Features | AUPRC | Faulty welds caught | False alarm rate | Trained on shuffled labels: AUPRC |
|---|---|---|---|---|---|
| Logistic regression | summary | 0.1267 ± 0.0059 | 0.2304 ± 0.0258 | 0.0506 ± 0.0047 | 0.0434 ± 0.0158 |
| Logistic regression | summary+shape | 0.2166 ± 0.0182 | 0.4354 ± 0.101 | 0.0504 ± 0.0135 | 0.0382 ± 0.0078 |
| Gradient boosting | summary | 0.4055 ± 0.0185 | 0.5291 ± 0.0538 | 0.0514 ± 0.0085 | 0.0375 ± 0.0098 |
| Gradient boosting | summary+shape | 0.3762 ± 0.0232 | 0.4962 ± 0.0571 | 0.0482 ± 0.0168 | 0.0393 ± 0.0141 |
| ECOD (unsupervised) | summary+shape | 0.0606 ± 0.001 | 0.0987 ± 0.0258 | 0.0497 ± 0.0072 | n/a (planted control 1.0) |
| Isolation Forest (unsupervised) | summary+shape | 0.0719 ± 0.0048 | 0.081 ± 0.041 | 0.0494 ± 0.0119 | n/a (planted control 1.0) |

Fields: `summary.<model>__<features>.auprc`, `.recall_at_threshold`, `.fpr_at_threshold`,
`.control_shuffled_train_auprc` (supervised) or `.control_planted_auprc_min` (unsupervised).

**Findings (plan task, not an RQ result):**

- Supervised models across unseen car bodies find weld faults far above chance. Gradient
  boosting on the 18 summary features reaches AUPRC 0.4055 (base rate 0.0400) and catches about
  half the faulty welds at the 5% false-alarm budget.
- What the controls show: trained on shuffled labels, every supervised model falls to the base
  rate (0.0375–0.0434), so the evaluation side (thresholds, label indexing, car-body splits) does
  not produce the gain by itself. This control **cannot** detect a feature that leaks the label;
  that is excluded by construction instead: features are computed from the three curves only
  (`curve_features`, `shape_features`), and `Fault` is a metadata column the models never get.
- Shape features help the linear model (0.1267 to 0.2166) but not gradient boosting (0.4055 to
  0.3762; the intervals overlap slightly), and do not rescue the unsupervised detectors (ECOD
  0.0606, Isolation Forest 0.0719). The weld-fault signal is learnable from labels but is not an
  outlier signal in these features.
- What this means for ForgeGuard (reasoning): the fault side (PdM) should use a supervised
  model where labelled faults exist, and keep unsupervised detectors for attack and novelty
  detection. 79 faults is small; the CIs above do not include the sampling error of that.
- Earlier version (4 Dec, same day): "active" meant |x| > 1e-9 and resistance used current above
  0.1% of peak, so a noisy baseline or a near-zero current sample could distort the features
  (found in review). Its shape numbers (logistic regression 0.2182, gradient boosting 0.3701) are
  withdrawn.

## Budget and controls (3 Dec 2026)

- Budget: Bosch runs and Polito welds have no continuous timeline, so the false-alarm budget
  for these run-level baselines is 5% of good runs or welds, fixed before test results. The
  per-machine-per-day budget applies to the time-series data (HAI, welding guns).
- End-to-end control: 20 planted rows (copies of calibration good rows, every raw feature
  outside the range of all real rows, labelled faulty) pass through the same imputation,
  scaling, scoring and label indexing; they must reach AUPRC >= 0.9 against calibration good
  rows or the detector is reported as `control_failed` with no metrics. It fails on constant
  scores, row/label misalignment, or a scaling step that hides them (`tests/test_eval_helpers.py`).
  It does not show a detector is fitted well. Two earlier designs worked on already scaled
  rows and could not see scaling or label faults; they were replaced.
- ECOD is our own implementation scored against the training ECDF only; it equals pyod's score
  for a one-row batch (tested), and a row's score no longer depends on the rows scored with it.

## HAI 21.03 (checked 2 Dec 2026)

See the README smoke-run table (`results/hai_baseline/summary.json`). Attacks only, no faults.

## Still to check

- Car body-shop welding-gun data (Wang et al. 2024), Zenodo 7655193: needs a browser download.
- Faramondi water HIL: needs a free IEEE login.
- ATT&CK for ICS STIX data: next in the plan.
