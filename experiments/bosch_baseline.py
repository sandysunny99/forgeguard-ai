"""Bosch CNC baseline: light detectors, split by time period (Phase 1A baseline, no RQ).

Protocol (fixed before looking at test results; revised 3 Dec 2026 after two reviews):
* features per run (bosch_cnc.features_v2), cached as Parquet next to a fingerprint of the
  exact .h5 files read and of the extractor source; any change re-extracts;
* train = runs from 2019; test = all runs from 2020-2021 (time-period split, never random
  runs, because the period shifts the signal about as much as a fault does);
* split calibration: inside every (machine, op, training period) group, the last 25% of good
  runs by file order (rounded down; groups of 1-3 runs give none) are calibration runs and the
  rest are fit runs, so both cover the same machines, processes and periods. (A time-ordered
  split, fit Feb 2019 / calibrate Aug 2019, was tried first: Feb 2019 has no M03 runs and at
  most 5 good runs per process, so the control failed.) The detector is fit on the fit runs;
  the threshold is the 95th percentile of its scores on the calibration runs; the same fitted
  model scores the test runs (5% false alarms on good runs is the budget, per run);
* features scaled per (machine, op) with median/IQR of the *fit* good runs only (fallback:
  per machine, then all fit runs);
* 5 seeds (Isolation Forest varies; robust z and ECOD do not);
* end-to-end control: 20 planted runs (copies of calibration good runs with every raw feature
  outside the range of all real runs, label "bad") go through the same scaling, scoring and
  label indexing; they must rank above the calibration good runs (AUPRC >= 0.9) or the
  detector is recorded as control_failed with no metrics. The AUPRC for 3 scaled features
  moved 8 IQR further out is recorded as a sensitivity number (not a gate); AUPRC against
  shuffled test labels is recorded for reference.

Usage: python experiments/bosch_baseline.py [--root data/raw/bosch_cnc]
(the first run extracts features, about 1.5 minutes on 2 CPUs)
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from forgeguard.config import load_config
from forgeguard.data import bosch_cnc
from forgeguard.data.bosch_cnc import extract_all, period_order
from forgeguard.data.registry import fingerprint_tree, sha256_file
from forgeguard.detect.baselines import make
from forgeguard.detect.scaling import robust_scale_by_group
from forgeguard.eval.controls import ControlFailed, plant_beyond_range, planted_outlier_auprc, require
from forgeguard.eval.metrics import auprc, mean_ci95, run_level_metrics
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, time_period_split

META = ["file", "machine", "period", "op", "label", "n_samples"]
DETECTORS = ("robust_z", "ecod", "isolation_forest")
N_PLANTED = 20
CAL_FRACTION = 0.25
SUMMARY_KEYS = ("auprc", "recall_at_threshold", "fpr_at_threshold", "control_planted_auprc",
                "sensitivity_planted_3feat_auprc", "control_auprc_shuffled_labels",
                "train_bad_recall_at_threshold")


def load_features(root: Path, cache: Path) -> tuple[pd.DataFrame, str]:
    data_fp = fingerprint_tree(root)
    code = sha256_file(bosch_cnc.__file__)
    key = hashlib.sha256(f"{data_fp}:{code}".encode()).hexdigest()
    meta = cache.with_suffix(".json")
    if not (cache.exists() and meta.exists() and json.loads(meta.read_text()).get("cache_key") == key):
        cache.parent.mkdir(parents=True, exist_ok=True)
        extract_all(root).to_parquet(cache)
        meta.write_text(json.dumps({"cache_key": key, "fingerprint": data_fp, "extractor_sha256": code,
                                    "root": str(root)}))
    return pd.read_parquet(cache).reset_index(drop=True), data_fp


def calibration_split(df: pd.DataFrame, train_periods: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Fit and calibration masks: in each (machine, op, training period) group of good runs, the
    last CAL_FRACTION by file order (rounded down) calibrate and the rest fit."""
    train_good = (df["label"] == "good").to_numpy() & np.isin(df["period"], train_periods)
    cal_rows = np.zeros(len(df), bool)
    for _, grp in df[train_good].groupby(["machine", "op", "period"]):
        files = grp.sort_values("file").index.to_numpy()
        n_cal = int(len(files) * CAL_FRACTION)
        if n_cal:
            cal_rows[files[-n_cal:]] = True
    return train_good & ~cal_rows, cal_rows


def fit_model(det: str, seed: int, cfg: dict, x: np.ndarray):
    kw = {}
    if det == "isolation_forest":
        kw = {**cfg["detectors"]["isolation_forest"]}
        kw["max_samples"] = min(kw["max_samples"], len(x))
    elif det == "robust_z":
        kw = {"std_floor": cfg["detectors"]["robust_z"]["std_floor"]}
    return make(det, seed=seed, **kw).fit(x)


def main() -> None:
    cfg = load_config("light")
    raw, processed, results = (Path(cfg["paths"][k]) for k in ("raw", "processed", "results"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(raw / "bosch_cnc"), help="the data/ folder of the Bosch repo")
    ap.add_argument("--features", default=str(processed / "bosch_features.parquet"))
    ap.add_argument("--out", default=str(results / "bosch_baseline"))
    ap.add_argument("--train-years", default="2019")
    ap.add_argument("--quantile", type=float, default=0.95)
    a = ap.parse_args()

    out = Path(a.out)
    for old in out.glob("*.json"):  # never mix files from an earlier protocol
        old.unlink()

    df, fingerprint = load_features(Path(a.root), Path(a.features))
    feats = [c for c in df.columns if c not in META]
    years = tuple(a.train_years.split(","))
    train_periods = sorted({p for p in df["period"] if p.endswith(years)}, key=period_order)
    tr, te = time_period_split(df["period"], train_periods)
    assert_no_leak(df["period"], tr, te)
    period = df["period"].to_numpy()
    good = (df["label"] == "good").to_numpy()
    fit_rows, cal_rows = calibration_split(df, train_periods)
    bad_tr = np.flatnonzero(np.isin(period, train_periods) & ~good)
    vals = df[feats].to_numpy(float)
    lo, hi, center = np.nanmin(vals, 0), np.nanmax(vals, 0), np.nanmedian(vals[fit_rows], 0)

    summary = {}
    for det in DETECTORS:
        runs, payloads = [], []
        try:
            for seed in cfg["seeds"]:
                rng = np.random.default_rng(seed)
                with timed() as tm:
                    # planted runs: copies of calibration good runs, appended with label "bad"
                    src = rng.choice(np.flatnonzero(cal_rows), size=N_PLANTED, replace=False)
                    planted = df.iloc[src].copy()
                    planted[feats] = plant_beyond_range(planted[feats].to_numpy(float), lo, hi, center)
                    planted["label"], planted["period"] = "bad", "planted"
                    aug = pd.concat([df, planted], ignore_index=True)
                    n0 = len(df)
                    fit_aug = np.r_[fit_rows, np.zeros(N_PLANTED, bool)]
                    keys = [aug["machine"] + "/" + aug["op"], aug["machine"]]
                    x = robust_scale_by_group(aug[feats], fit_aug, keys).to_numpy()
                    y = (aug["label"] == "bad").to_numpy(int)

                    model = fit_model(det, seed, cfg, x[fit_aug])
                    cal_idx = np.flatnonzero(cal_rows)
                    th = float(np.quantile(model.score(x[cal_idx]), a.quantile))
                    ctl_idx = np.r_[cal_idx, np.arange(n0, n0 + N_PLANTED)]
                    ctl = require(auprc(model.score(x[ctl_idx]), y[ctl_idx]),
                                  f"seed {seed}")
                    sens = planted_outlier_auprc(model.score, x[cal_idx], rng, n_features=3)

                    s_te = model.score(x[te])
                    m = run_level_metrics(s_te, y[te], th)
                    m["control_planted_auprc"] = ctl
                    m["sensitivity_planted_3feat_auprc"] = sens
                    m["control_auprc_shuffled_labels"] = auprc(s_te, rng.permutation(y[te]))
                    m["train_bad_recall_at_threshold"] = float((model.score(x[bad_tr]) > th).mean())
                    per_period = {}
                    for p in sorted(set(period[te]), key=period_order):
                        k = te[period[te] == p]
                        per_period[p] = run_level_metrics(model.score(x[k]), y[k], th)
                run = {"detector": det, "seed": seed, "threshold": th, **m, **tm}
                payloads.append((f"{det}_seed{seed}", {
                    "rq": "baseline (Phase 1A, no RQ)",
                    "dataset": "Bosch CNC (boschresearch/CNC_Machining)",
                    "dataset_fingerprint": fingerprint, "features_sha256": sha256_file(a.features),
                    "split": {"train_periods": train_periods, "n_fit_good": int(fit_rows.sum()),
                              "n_calibration_good": int(cal_rows.sum())},
                    "threshold_rule": f"quantile {a.quantile} of scores on the last {CAL_FRACTION:.0%} of "
                                      "training good runs per (machine, op, period), same model as test",
                    "metrics": run, "per_test_period": per_period,
                }))
                runs.append(run)
        except ControlFailed as e:
            # the detector is not valid on this data; record why and report no metrics for it
            summary[det] = {"status": "control_failed", "reason": str(e)}
            save_result(out, f"{det}_control_failed", {"rq": "baseline (Phase 1A, no RQ)", **summary[det]})
            continue
        for name, payload in payloads:  # per-seed files only once every seed passed its control
            save_result(out, name, payload)
        summary[det] = {"status": "ok"} | {k: mean_ci95([r[k] for r in runs]) for k in SUMMARY_KEYS}
    path = save_result(out, "summary", {
        "rq": "baseline (Phase 1A, no RQ)", "dataset_fingerprint": fingerprint,
        "train_periods": train_periods, "n_fit_good": int(fit_rows.sum()), "n_calibration_good": int(cal_rows.sum()),
        "n_test": int(len(te)), "n_test_bad": int((~good[te]).sum()),
        "base_rate": float((~good[te]).mean()), "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
