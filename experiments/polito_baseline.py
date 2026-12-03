"""Polito spot-welding baseline: light detectors, split by car body (Phase 1A, no RQ yet).

Data: smartdatapolito/resistance_spot_welding_dataset (CC BY-NC 4.0, research use only).

Protocol (fixed before looking at test results):
* per-weld curve features (data.polito.curve_features); all-zero force curves = missing force,
  filled with the training median (the 0/1 missing flag is not a detector input);
* for each seed, 5 folds by car body (GroupKFold with a seeded shuffle of car bodies), so no
  car body is in train and test; out-of-fold scores pooled over the 5 folds;
* detectors fit on the training folds' good welds only; missing values filled with the
  training median; features robust-scaled on training good welds;
* threshold = 95th percentile of training good scores (5% false alarms per weld budget);
* 5 seeds = 5 different car-body partitions (and Isolation Forest seeds);
* failure control: AUPRC against shuffled labels must sit near the base rate.

Usage: python experiments/polito_baseline.py [--data data/raw/polito]
"""

from __future__ import annotations

import argparse

import numpy as np

from forgeguard.config import load_config
from forgeguard.data import polito
from forgeguard.data.registry import hash_files
from forgeguard.detect.baselines import make
from forgeguard.eval.metrics import auprc, mean_ci95
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, group_kfold

# force_missing is kept for analysis but not fed to detectors: a 0/1 column has zero spread,
# so robust scaling would turn every missing-force weld into an extreme outlier.
META = ["Car Body", "Welding Spot", "Date", "Fault", "force_missing"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/raw/polito")
    ap.add_argument("--out", default="results/polito_baseline")
    ap.add_argument("--quantile", type=float, default=0.95)
    a = ap.parse_args()
    cfg = load_config("light")
    raw = polito.load(a.data)
    data_hash = hash_files([f"{a.data}/{n}.csv" for n in ("labels", "current", "voltage", "force")])
    df = polito.curve_features(raw)
    feats = [c for c in df.columns if c not in META]
    x_all = df[feats].to_numpy(float)
    y = df["Fault"].to_numpy(int)
    groups = df["Car Body"].to_numpy()

    summary = {}
    for det in ("robust_z", "ecod", "isolation_forest"):
        runs = []
        for seed in cfg["seeds"]:
            with timed() as tm:
                oof = np.full(len(df), np.nan)
                alarm = np.zeros(len(df), dtype=bool)
                for tr, te in group_kfold(groups, k=5, seed=seed):
                    assert_no_leak(groups, tr, te)
                    good = tr[y[tr] == 0]
                    med = np.nanmedian(x_all[good], axis=0)
                    x = np.where(np.isnan(x_all), med, x_all)
                    q1, q3 = np.percentile(x[good], [25, 75], axis=0)
                    x = (x - med) / np.where(q3 - q1 > 0, q3 - q1, 1e-6)
                    kw = cfg["detectors"]["isolation_forest"] if det == "isolation_forest" else {}
                    if det == "isolation_forest":
                        kw = {**kw, "max_samples": min(kw["max_samples"], len(good))}
                    model = make(det, seed=seed, **kw).fit(x[good])
                    th = float(np.quantile(model.score(x[good]), a.quantile))
                    oof[te] = model.score(x[te])
                    alarm[te] = oof[te] > th
                run = {
                    "detector": det, "seed": seed, "auprc": auprc(oof, y),
                    "recall_at_threshold": float(alarm[y == 1].mean()),
                    "fpr_at_threshold": float(alarm[y == 0].mean()),
                    "control_auprc_shuffled_labels": auprc(oof, np.random.default_rng(seed).permutation(y)),
                    "base_rate": float(y.mean()), **tm,
                }
            save_result(a.out, f"{det}_seed{seed}", {
                "rq": "Phase 1A baseline (no RQ)", "dataset": "Polito resistance spot welding (CC BY-NC 4.0)",
                "dataset_sha256": data_hash, "split": "GroupKFold k=5 by car body, seeded",
                "threshold_rule": f"quantile {a.quantile} of training good scores, per fold",
                "n_features": len(feats), "metrics": run,
            })
            runs.append(run)
        summary[det] = {k: mean_ci95([r[k] for r in runs]) for k in
                        ("auprc", "recall_at_threshold", "fpr_at_threshold", "control_auprc_shuffled_labels")}
    path = save_result(a.out, "summary", {"dataset_sha256": data_hash, "n_welds": int(len(df)),
                                          "n_faulty": int(y.sum()), "base_rate": float(y.mean()),
                                          "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
