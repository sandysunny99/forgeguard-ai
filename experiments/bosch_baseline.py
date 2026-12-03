"""Bosch CNC baseline: light detectors, split by time period (Phase 1A, no RQ yet).

Protocol (fixed before looking at test results):
* features per run from ``data/processed/bosch_features.parquet`` (bosch_cnc.features_v2);
* train = good runs from 2019 periods; test = all runs from 2020-2021 (time-period split,
  never random runs, because the period shifts the signal about as much as a fault does);
* normalise each feature per (machine, op) with the median/IQR of that group's *training*
  good runs (groups with no training runs fall back to the machine's training runs);
* threshold = 95th percentile of the detector's scores on training good runs (a 5% false
  alarm budget per run; the per-day budget does not apply to separate runs);
* 5 seeds (Isolation Forest varies; robust z and ECOD do not);
* failure control: AUPRC against shuffled test labels must sit near the base rate.

Usage: python experiments/bosch_baseline.py [--root data/raw/bosch_cnc]
(features are extracted once, about 1.5 minutes on 2 CPUs, and cached as Parquet)
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from forgeguard.config import load_config
from forgeguard.data.bosch_cnc import extract_all, period_order
from forgeguard.data.registry import sha256_file
from forgeguard.detect.baselines import make
from forgeguard.eval.metrics import auprc, mean_ci95, run_level_metrics
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, time_period_split

META = ["file", "machine", "period", "op", "label", "n_samples"]


def normalise(df: pd.DataFrame, train_idx: np.ndarray, feats: list[str]) -> pd.DataFrame:
    out = df[feats].astype(float).copy()
    train_good = df.iloc[train_idx]
    train_good = train_good[train_good["label"] == "good"]
    for (m, op), g in df.groupby(["machine", "op"]):
        ref = train_good[(train_good["machine"] == m) & (train_good["op"] == op)]
        if len(ref) < 5:
            ref = train_good[train_good["machine"] == m]
        med = ref[feats].median()
        iqr = (ref[feats].quantile(0.75) - ref[feats].quantile(0.25)).replace(0, np.nan).fillna(1e-6)
        out.loc[g.index] = (df.loc[g.index, feats] - med) / iqr
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="data/raw/bosch_cnc", help="the data/ folder of the Bosch repo")
    ap.add_argument("--features", default="data/processed/bosch_features.parquet")
    ap.add_argument("--out", default="results/bosch_baseline")
    ap.add_argument("--train-years", default="2019")
    ap.add_argument("--quantile", type=float, default=0.95)
    a = ap.parse_args()
    cfg = load_config("light")

    if not Path(a.features).exists():
        Path(a.features).parent.mkdir(parents=True, exist_ok=True)
        extract_all(a.root).to_parquet(a.features)
    df = pd.read_parquet(a.features).reset_index(drop=True)
    feats = [c for c in df.columns if c not in META]
    train_periods = sorted({p for p in df["period"] if p.endswith(tuple(a.train_years.split(",")))},
                           key=period_order)
    tr, te = time_period_split(df["period"], train_periods)
    assert_no_leak(df["period"], tr, te)
    x = normalise(df, tr, feats).to_numpy()
    y = (df["label"] == "bad").astype(int).to_numpy()
    fit_idx = tr[y[tr] == 0]
    feat_hash = sha256_file(a.features)

    summary = {}
    for det in ("robust_z", "ecod", "isolation_forest"):
        runs = []
        for seed in cfg["seeds"]:
            with timed() as tm:
                kw = cfg["detectors"]["isolation_forest"] if det == "isolation_forest" else {}
                if det == "isolation_forest":
                    kw = {**kw, "max_samples": min(kw["max_samples"], len(fit_idx))}
                model = make(det, seed=seed, **kw).fit(x[fit_idx])
                s_fit, s_te = model.score(x[fit_idx]), model.score(x[te])
                th = float(np.quantile(s_fit, a.quantile))
                m = run_level_metrics(s_te, y[te], th)
                m["control_auprc_shuffled_labels"] = auprc(s_te, np.random.default_rng(seed).permutation(y[te]))
                per_period = {}
                for p in sorted(set(df["period"].iloc[te]), key=period_order):
                    k = te[df["period"].iloc[te].to_numpy() == p]
                    per_period[p] = run_level_metrics(model.score(x[k]), y[k], th)
                m["train_bad_recall_at_threshold"] = float((model.score(x[tr][y[tr] == 1]) > th).mean())
            run = {"detector": det, "seed": seed, "threshold": th, **m, **tm}
            save_result(a.out, f"{det}_seed{seed}", {
                "rq": "Phase 1A baseline (no RQ)", "dataset": "Bosch CNC (boschresearch/CNC_Machining)",
                "features_sha256": feat_hash, "split": {"train_periods": train_periods,
                                                        "n_train": int(len(tr)), "n_fit_good": int(len(fit_idx))},
                "threshold_rule": f"quantile {a.quantile} of training good scores",
                "metrics": run, "per_test_period": per_period,
            })
            runs.append(run)
        summary[det] = {k: mean_ci95([r[k] for r in runs]) for k in
                        ("auprc", "recall_at_threshold", "fpr_at_threshold",
                         "control_auprc_shuffled_labels", "train_bad_recall_at_threshold")}
    path = save_result(a.out, "summary", {"features_sha256": feat_hash, "train_periods": train_periods,
                                          "n_test": int(len(te)), "n_test_bad": int(y[te].sum()),
                                          "base_rate": float(y[te].mean()), "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
