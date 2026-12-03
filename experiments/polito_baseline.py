"""Polito spot-welding baseline: light detectors, split by car body (Phase 1A baseline, no RQ).

Data: smartdatapolito/resistance_spot_welding_dataset (CC BY-NC 4.0, research use only).

Protocol (fixed before looking at test results):
* per-weld curve features (data.polito.curve_features); all-zero force curves = missing force,
  filled with the reference median (the 0/1 missing flag is not a detector input);
* for each seed, 5 outer folds by car body (GroupKFold with a seeded shuffle of car bodies), so
  no car body is in train and test; out-of-fold scores pooled over the 5 folds;
* detectors fit on the training folds' good welds only; imputation and robust scaling use
  those good welds only;
* threshold = 95th percentile of **held-out** training good scores: 4 inner folds by car body
  inside the training folds, fit on 3, score the good welds of the 4th. Scoring the rows a
  detector was fitted on would bias the threshold low;
* 5 seeds = 5 different car-body partitions (and Isolation Forest seeds);
* controls: gross planted outliers (outside the normal range in every feature) among held-out good welds must be
  found, or the detector is recorded as control_failed with no metrics;
  the AUPRC for 3 features moved 8 IQR further out is recorded as a sensitivity number (not a gate);
  AUPRC against shuffled labels is recorded for reference.

Usage: python experiments/polito_baseline.py [--data data/raw/polito]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np

from forgeguard.config import load_config
from forgeguard.data import polito
from forgeguard.data.registry import hash_files
from forgeguard.detect.baselines import make
from forgeguard.eval.controls import ControlFailed, planted_outlier_auprc, planted_outlier_check
from forgeguard.eval.metrics import auprc, mean_ci95
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, group_kfold

# force_missing is kept for analysis but not fed to detectors: a 0/1 column has zero spread,
# so robust scaling would turn every missing-force weld into an extreme outlier.
META = ["Car Body", "Welding Spot", "Date", "Fault", "force_missing"]
DETECTORS = ("robust_z", "ecod", "isolation_forest")


def prepare(x_all: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Impute with the reference median, then (x - median) / IQR from reference rows only."""
    med = np.nanmedian(x_all[ref], axis=0)
    x = np.where(np.isnan(x_all), med, x_all)
    q1, q3 = np.percentile(x[ref], [25, 75], axis=0)
    return (x - med) / np.where(q3 - q1 > 0, q3 - q1, 1e-6)


def fit(det: str, seed: int, cfg: dict, x: np.ndarray, ref: np.ndarray):
    kw = {}
    if det == "isolation_forest":
        kw = {**cfg["detectors"]["isolation_forest"]}
        kw["max_samples"] = min(kw["max_samples"], int(ref.size))
    elif det == "robust_z":
        kw = {"std_floor": cfg["detectors"]["robust_z"]["std_floor"]}
    return make(det, seed=seed, **kw).fit(x[ref])


def main() -> None:
    cfg = load_config("light")
    raw_dir, results = (Path(cfg["paths"][k]) for k in ("raw", "results"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(raw_dir / "polito"))
    ap.add_argument("--out", default=str(results / "polito_baseline"))
    ap.add_argument("--quantile", type=float, default=0.95)
    a = ap.parse_args()

    raw = polito.load(a.data)
    data_hash = hash_files([Path(a.data) / f"{n}.csv" for n in ("labels", "current", "voltage", "force")])
    df = polito.curve_features(raw)
    feats = [c for c in df.columns if c not in META]
    x_all = df[feats].to_numpy(float)
    y = df["Fault"].to_numpy(int)
    groups = df["Car Body"].to_numpy()

    summary = {}
    for det in DETECTORS:
        runs = []
        try:
            for seed in cfg["seeds"]:
                rng = np.random.default_rng(seed)
                with timed() as tm:
                    oof = np.full(len(df), np.nan)
                    alarm = np.zeros(len(df), dtype=bool)
                    ths, planted, sens = [], [], []
                    for tr, te in group_kfold(groups, k=5, seed=seed):
                        assert_no_leak(groups, tr, te)
                        # held-out calibration: inner folds by car body inside the training folds
                        cal = []
                        for itr, ite in group_kfold(groups[tr], k=4, seed=seed):
                            itr, ite = tr[itr], tr[ite]
                            assert_no_leak(groups, itr, ite)
                            ref = itr[y[itr] == 0]
                            held = ite[y[ite] == 0]
                            x_cv = prepare(x_all, ref)
                            m_cv = fit(det, seed, cfg, x_cv, ref)
                            cal.append(m_cv.score(x_cv[held]))
                            planted.append(planted_outlier_check(m_cv.score, x_cv[held], rng))
                            sens.append(planted_outlier_auprc(m_cv.score, x_cv[held], rng, n_features=3))
                        th = float(np.quantile(np.concatenate(cal), a.quantile))
                        ths.append(th)
                        good = tr[y[tr] == 0]
                        x = prepare(x_all, good)
                        model = fit(det, seed, cfg, x, good)
                        oof[te] = model.score(x[te])
                        alarm[te] = oof[te] > th
                    run = {
                        "detector": det, "seed": seed, "auprc": auprc(oof, y),
                        "recall_at_threshold": float(alarm[y == 1].mean()),
                        "fpr_at_threshold": float(alarm[y == 0].mean()),
                        "control_planted_auprc_min": float(min(planted)),
                        "sensitivity_planted_3feat_auprc": float(np.mean(sens)),
                        "control_auprc_shuffled_labels": auprc(oof, rng.permutation(y)),
                        "base_rate": float(y.mean()), "thresholds_per_fold": ths, **tm,
                    }
                save_result(a.out, f"{det}_seed{seed}", {
                    "rq": "baseline (Phase 1A, no RQ)",
                    "dataset": "Polito resistance spot welding (CC BY-NC 4.0, research only)",
                    "dataset_sha256": data_hash, "split": "GroupKFold k=5 by car body, seeded",
                    "threshold_rule": f"quantile {a.quantile} of held-out training good scores "
                                      "(4 inner car-body folds), per outer fold",
                    "n_features": len(feats), "metrics": run,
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
                         "control_auprc_shuffled_labels")}
    path = save_result(a.out, "summary", {
        "rq": "baseline (Phase 1A, no RQ)", "dataset_sha256": data_hash, "n_welds": int(len(df)),
        "n_faulty": int(y.sum()), "base_rate": float(y.mean()), "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
