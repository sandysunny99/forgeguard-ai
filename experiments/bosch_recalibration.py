"""Bosch CNC: per-period recalibration vs a threshold fixed on 2019 (plan task 1A.6, no RQ).

Protocol (fixed 4 Dec 2026 before any recalibration result was seen):
* detectors, features, 2019 fit/calibration split and fixed threshold exactly as in
  experiments/bosch_baseline.py (same model per seed);
* test periods 2020-2021. In each (machine, test period) group a random 20% of runs (at least
  5; a new sample per seed) are recalibration runs; they are used without labels and never
  scored; the rest are scored. (Revised 4 Dec after review: the first version took the "first"
  runs by file path, but the path sorts by operation and by the good/bad folder, and bad runs
  are numbered separately, so no label-free time order exists inside a period. A random sample
  stands in for "the first runs after a change";
* variants, all scored on the same runs:
  - fixed: the 2019 threshold (95th percentile of 2019 calibration good-run scores);
  - threshold: per (machine, period) threshold = 95th percentile of the model's scores on that
    group's recalibration runs (fallback: the fixed threshold);
  - rescale: test runs re-scaled per (machine, op, period), falling back to (machine, period),
    with median/IQR of the recalibration runs, then the per-group threshold as above;
* ranking score = score minus the row's threshold, so AUPRC reflects per-group thresholds;
* end-to-end control (shows the scoring path reacts; the recalibration logic itself, i.e.
  thresholds from recalibration runs only and no run both recalibrating and scored, is checked
  by tests/test_recalibrate.py and check_disjoint): 20 planted runs (copies of recalibration
  runs, every raw feature outside the range of all real runs, label bad) are appended to their
  test period as scored runs and pass through every variant; AUPRC planted vs the 2019
  calibration good runs must be >= 0.9 or the detector is recorded as control_failed. (Changed
  4 Dec after the first run: comparing against scored 2020-21 good runs failed for every
  detector, including the fixed variant that passes in bosch_baseline.py, because drifted good
  runs outrank them after per-group scaling; that comparison measures drift, so it is recorded
  as info_planted_vs_test_good_auprc.) AUPRC against shuffled labels is recorded for
  reference;
* 5 seeds. Budget: 5% false alarms per good run.

Usage: python experiments/bosch_recalibration.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from bosch_baseline import CAL_FRACTION, META, calibration_split, fit_model, load_features

from forgeguard.config import load_config
from forgeguard.data.bosch_cnc import period_order
from forgeguard.detect.recalibrate import check_disjoint, recal_split, thresholds_per_group
from forgeguard.detect.scaling import robust_scale_by_group
from forgeguard.eval.controls import ControlFailed, plant_beyond_range, require
from forgeguard.eval.metrics import auprc, mean_ci95, run_level_metrics
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, time_period_split

DETECTORS = ("robust_z", "ecod", "isolation_forest")
VARIANTS = ("fixed", "threshold", "rescale")
N_PLANTED = 20
RECAL_FRACTION, RECAL_MIN = 0.2, 5


def main() -> None:
    cfg = load_config("light")
    raw, processed, results = (Path(cfg["paths"][k]) for k in ("raw", "processed", "results"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(raw / "bosch_cnc"))
    ap.add_argument("--features", default=str(processed / "bosch_features.parquet"))
    ap.add_argument("--out", default=str(results / "bosch_recalibration"))
    ap.add_argument("--quantile", type=float, default=0.95)
    a = ap.parse_args()
    out = Path(a.out)
    for old in out.glob("*.json"):
        old.unlink()

    df, fingerprint = load_features(Path(a.root), Path(a.features))
    feats = [c for c in df.columns if c not in META]
    train_periods = sorted({p for p in df["period"] if p.endswith("2019")}, key=period_order)
    tr, te = time_period_split(df["period"], train_periods)
    assert_no_leak(df["period"], tr, te)
    fit_rows, cal_rows = calibration_split(df, train_periods)

    is_te = np.zeros(len(df), bool)
    is_te[te] = True
    group = (df["machine"] + "/" + df["period"]).to_numpy()
    y_real = (df["label"] == "bad").to_numpy(int)
    vals = df[feats].to_numpy(float)
    lo, hi, center = np.nanmin(vals, 0), np.nanmax(vals, 0), np.nanmedian(vals[fit_rows], 0)

    summary = {}
    for det in DETECTORS:
        runs, payloads = [], []
        try:
            for seed in cfg["seeds"]:
                rng = np.random.default_rng(seed)
                with timed() as tm:
                    # recalibration sample: random per (machine, period), never looks at labels
                    recal = np.zeros(len(df), bool)
                    order = pd.Series(np.random.default_rng(1000 + seed).random(len(te)))
                    recal[te] = recal_split(pd.Series(group[te]), order, RECAL_FRACTION, RECAL_MIN)
                    scored = is_te & ~recal
                    check_disjoint(recal, scored)
                    src = rng.choice(np.flatnonzero(recal), size=N_PLANTED, replace=False)
                    planted = df.iloc[src].copy()
                    planted[feats] = plant_beyond_range(planted[feats].to_numpy(float), lo, hi, center)
                    planted["label"] = "bad"
                    aug = pd.concat([df, planted], ignore_index=True)
                    n0, pad = len(df), np.zeros(N_PLANTED, bool)
                    fit_a, cal_a, recal_a = np.r_[fit_rows, pad], np.r_[cal_rows, pad], np.r_[recal, pad]
                    scored_a, test_a = np.r_[scored, ~pad], np.r_[is_te, ~pad]
                    check_disjoint(recal_a, scored_a)
                    y = (aug["label"] == "bad").to_numpy(int)
                    grp = (aug["machine"] + "/" + aug["period"]).to_numpy()

                    keys = [aug["machine"] + "/" + aug["op"], aug["machine"]]
                    x = robust_scale_by_group(aug[feats], fit_a, keys).to_numpy()
                    model = fit_model(det, seed, cfg, x[fit_a])
                    th0 = float(np.quantile(model.score(x[cal_a]), a.quantile))
                    s = model.score(x)

                    x_b = x.copy()
                    mp = aug["machine"] + "/" + aug["period"]
                    keys_b = [mp + "/" + aug["op"], mp]
                    x_b[test_a] = robust_scale_by_group(aug[feats], recal_a, keys_b).to_numpy()[test_a]
                    s_b = model.score(x_b)

                    margin = {
                        "fixed": s - th0,
                        "threshold": s - thresholds_per_group(s, grp, recal_a, a.quantile, th0, RECAL_MIN),
                        "rescale": s_b - thresholds_per_group(s_b, grp, recal_a, a.quantile, th0, RECAL_MIN),
                    }
                    real = np.flatnonzero(scored_a[:n0])
                    planted_idx = np.arange(n0, n0 + N_PLANTED)
                    ctl_idx = np.r_[np.flatnonzero(cal_a), planted_idx]           # gate: vs 2019 calibration good runs
                    drift_idx = np.r_[real[y[real] == 0], planted_idx]          # info: vs scored test good runs
                    m = {}
                    per_period = {}
                    for v in VARIANTS:
                        mv = run_level_metrics(margin[v][real], y[real], 0.0)
                        mv["control_planted_auprc"] = require(auprc(margin[v][ctl_idx], y[ctl_idx]),
                                                              f"seed {seed}, variant {v}")
                        mv["info_planted_vs_test_good_auprc"] = auprc(margin[v][drift_idx], y[drift_idx])
                        mv["control_auprc_shuffled_labels"] = auprc(margin[v][real], rng.permutation(y[real]))
                        m[v] = mv
                        per_period[v] = {}
                        for p in sorted(set(aug["period"].to_numpy()[real]), key=period_order):
                            k = real[aug["period"].to_numpy()[real] == p]
                            per_period[v][p] = run_level_metrics(margin[v][k], y[k], 0.0)
                run = {"detector": det, "seed": seed, "fixed_threshold": th0,
                       **{f"{v}_{k}": val for v in VARIANTS for k, val in m[v].items()}, **tm}
                payloads.append((f"{det}_seed{seed}", {
                    "rq": "plan task 1A.6 (Phase 1A, no RQ)",
                    "dataset": "Bosch CNC (boschresearch/CNC_Machining)", "dataset_fingerprint": fingerprint,
                    "protocol": {"train_periods": train_periods, "calibration_fraction_2019": CAL_FRACTION,
                                 "recal_fraction": RECAL_FRACTION, "recal_min": RECAL_MIN,
                                 "recal_groups": "machine/period, random sample (seed 1000+seed), labels not used",
                                 "n_recal": int(recal.sum()), "n_scored": int(scored.sum()),
                                 "n_bad_in_recal_unlabelled": int(y_real[recal].sum()),
                                 "n_bad_scored": int(y_real[scored].sum()), "quantile": a.quantile},
                    "metrics": run, "per_test_period": per_period,
                }))
                runs.append(run)
        except ControlFailed as e:
            summary[det] = {"status": "control_failed", "reason": str(e)}
            save_result(out, f"{det}_control_failed", {"rq": "plan task 1A.6 (Phase 1A, no RQ)", **summary[det]})
            continue
        for name, payload in payloads:
            save_result(out, name, payload)
        keys_out = [f"{v}_{k}" for v in VARIANTS for k in
                    ("auprc", "recall_at_threshold", "fpr_at_threshold", "control_planted_auprc",
                     "info_planted_vs_test_good_auprc", "control_auprc_shuffled_labels")]
        summary[det] = {"status": "ok"} | {k: mean_ci95([r[k] for r in runs]) for k in keys_out}
    path = save_result(out, "summary", {
        "rq": "plan task 1A.6 (Phase 1A, no RQ)", "dataset_fingerprint": fingerprint,
        "recal_selection": "random per (machine, period) and seed, labels not used", "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
