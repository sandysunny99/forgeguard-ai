"""Bosch CNC baseline: light detectors, split by time period (Phase 1A baseline, no RQ).

Protocol (fixed before looking at test results):
* features per run (bosch_cnc.features_v2), cached as Parquet next to a fingerprint of the
  exact .h5 files read; a different checkout is re-extracted, never silently reused;
* train = runs from 2019; test = all runs from 2020-2021 (time-period split, never random
  runs, because the period shifts the signal about as much as a fault does);
* features scaled per (machine, op) with median/IQR of *reference* good runs only
  (fallback: per machine, then all reference runs);
* threshold = 95th percentile of **held-out** training good scores: leave one training
  period out, fit on the other, score the left-out one. Scoring the rows a detector was
  fitted on would bias the threshold low;
* final detector fit on all training good runs;
* 5 seeds (Isolation Forest varies; robust z and ECOD do not);
* controls: gross planted outliers (outside the normal range in every feature) among held-out good runs must be
  found, or the detector is recorded as control_failed with no metrics;
  the AUPRC for 3 features moved 8 IQR further out is recorded as a sensitivity number (not a gate);
  AUPRC against shuffled test labels is recorded for reference.

Usage: python experiments/bosch_baseline.py [--root data/raw/bosch_cnc]
(the first run extracts features, about 1.5 minutes on 2 CPUs)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from forgeguard.config import load_config
from forgeguard.data.bosch_cnc import extract_all, period_order
from forgeguard.data.registry import fingerprint_tree, sha256_file
from forgeguard.detect.baselines import make
from forgeguard.detect.scaling import robust_scale_by_group
from forgeguard.eval.controls import ControlFailed, planted_outlier_auprc, planted_outlier_check
from forgeguard.eval.metrics import auprc, mean_ci95, run_level_metrics
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, time_period_split

META = ["file", "machine", "period", "op", "label", "n_samples"]
DETECTORS = ("robust_z", "ecod", "isolation_forest")


def load_features(root: Path, cache: Path) -> tuple[pd.DataFrame, str]:
    fp = fingerprint_tree(root)
    meta = cache.with_suffix(".json")
    if not (cache.exists() and meta.exists() and json.loads(meta.read_text()).get("fingerprint") == fp):
        cache.parent.mkdir(parents=True, exist_ok=True)
        extract_all(root).to_parquet(cache)
        meta.write_text(json.dumps({"fingerprint": fp, "root": str(root)}))
    return pd.read_parquet(cache).reset_index(drop=True), fp


def scaled(df: pd.DataFrame, feats: list[str], ref: np.ndarray) -> np.ndarray:
    keys = [df["machine"] + "/" + df["op"], df["machine"]]
    return robust_scale_by_group(df[feats], ref, keys).to_numpy()


def fit_score(det: str, seed: int, cfg: dict, x: np.ndarray, fit_rows: np.ndarray):
    kw = {}
    if det == "isolation_forest":
        kw = {**cfg["detectors"]["isolation_forest"]}
        kw["max_samples"] = min(kw["max_samples"], int(fit_rows.sum()))
    elif det == "robust_z":
        kw = {"std_floor": cfg["detectors"]["robust_z"]["std_floor"]}
    return make(det, seed=seed, **kw).fit(x[fit_rows])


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

    df, fingerprint = load_features(Path(a.root), Path(a.features))
    feats = [c for c in df.columns if c not in META]
    years = tuple(a.train_years.split(","))
    train_periods = sorted({p for p in df["period"] if p.endswith(years)}, key=period_order)
    tr, te = time_period_split(df["period"], train_periods)
    assert_no_leak(df["period"], tr, te)
    y = (df["label"] == "bad").to_numpy(int)
    is_train = np.zeros(len(df), bool)
    is_train[tr] = True
    train_good = is_train & (y == 0)
    period = df["period"].to_numpy()

    summary = {}
    for det in DETECTORS:
        runs = []
        try:
            for seed in cfg["seeds"]:
                rng = np.random.default_rng(seed)
                with timed() as tm:
                    # held-out calibration: leave one training period out
                    cal, planted, sens = [], [], []
                    for p in train_periods:
                        ref = train_good & (period != p)
                        held = train_good & (period == p)
                        x_cv = scaled(df, feats, ref)
                        m_cv = fit_score(det, seed, cfg, x_cv, ref)
                        cal.append(m_cv.score(x_cv[held]))
                        planted.append(planted_outlier_check(m_cv.score, x_cv[held], rng))
                        sens.append(planted_outlier_auprc(m_cv.score, x_cv[held], rng, n_features=3))
                    th = float(np.quantile(np.concatenate(cal), a.quantile))
                    # final model on all training good runs
                    x = scaled(df, feats, train_good)
                    model = fit_score(det, seed, cfg, x, train_good)
                    s_te = model.score(x[te])
                    m = run_level_metrics(s_te, y[te], th)
                    m["control_planted_auprc_min"] = float(min(planted))
                    m["sensitivity_planted_3feat_auprc"] = float(np.mean(sens))
                    m["control_auprc_shuffled_labels"] = auprc(s_te, rng.permutation(y[te]))
                    m["train_bad_recall_at_threshold"] = float((model.score(x[is_train & (y == 1)]) > th).mean())
                    per_period = {}
                    for p in sorted(set(period[te]), key=period_order):
                        k = te[period[te] == p]
                        per_period[p] = run_level_metrics(model.score(x[k]), y[k], th)
                run = {"detector": det, "seed": seed, "threshold": th, **m, **tm}
                save_result(a.out, f"{det}_seed{seed}", {
                    "rq": "baseline (Phase 1A, no RQ)",
                    "dataset": "Bosch CNC (boschresearch/CNC_Machining)",
                    "dataset_fingerprint": fingerprint, "features_sha256": sha256_file(a.features),
                    "split": {"train_periods": train_periods, "n_train": int(len(tr)),
                              "n_train_good": int(train_good.sum())},
                    "threshold_rule": f"quantile {a.quantile} of leave-one-training-period-out good scores",
                    "metrics": run, "per_test_period": per_period,
                })
                runs.append(run)
        except ControlFailed as e:
            # the detector is not valid on this data; record why and report no metrics for it
            summary[det] = {"status": "control_failed", "seed": seed, "reason": str(e)}
            save_result(a.out, f"{det}_control_failed", {"rq": "baseline (Phase 1A, no RQ)", **summary[det]})
            continue
        summary[det] = {"status": "ok"} | {k: mean_ci95([r[k] for r in runs]) for k in
                        ("auprc", "recall_at_threshold", "fpr_at_threshold", "control_planted_auprc_min",
                         "sensitivity_planted_3feat_auprc",
                         "control_auprc_shuffled_labels", "train_bad_recall_at_threshold")}
    path = save_result(a.out, "summary", {
        "rq": "baseline (Phase 1A, no RQ)", "dataset_fingerprint": fingerprint,
        "train_periods": train_periods, "n_test": int(len(te)), "n_test_bad": int(y[te].sum()),
        "base_rate": float(y[te].mean()), "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
