"""Polito spot-welding baseline: light detectors, split by car body (Phase 1A baseline, no RQ).

Data: smartdatapolito/resistance_spot_welding_dataset (CC BY-NC 4.0, research use only).

Protocol (fixed before looking at test results; revised 3 Dec 2026 after two reviews):
* per-weld curve features (data.polito.curve_features); all-zero force curves = missing force,
  filled with the fit median (the 0/1 missing flag is not a detector input);
* for each seed, 5 outer folds by car body (GroupKFold with a seeded shuffle of car bodies), so
  no car body is in train and test; out-of-fold scores pooled over the 5 folds;
* split calibration inside each outer training part: car bodies are split 3:1 (first of 4
  inner group folds); the detector is fit on good welds of the 3/4, the threshold is the 95th
  percentile of its scores on good welds of the other 1/4, and the same fitted model scores
  the test fold (5% false alarms per good weld is the budget);
* imputation and robust scaling use the fit good welds only;
* 5 seeds = 5 different car-body partitions (and Isolation Forest seeds);
* end-to-end control: per outer fold, 20 planted welds (copies of calibration good welds with
  every raw feature outside the range of all real welds, label faulty) go through the same
  imputation, scaling, scoring and label indexing; they must rank above the calibration good
  welds (AUPRC >= 0.9) or the detector is recorded as control_failed with no metrics. The AUPRC
  for 3 scaled features moved 8 IQR further out is a sensitivity number (not a gate); AUPRC
  against shuffled labels is recorded for reference.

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
from forgeguard.eval.controls import ControlFailed, plant_beyond_range, planted_outlier_auprc, require
from forgeguard.eval.metrics import auprc, mean_ci95
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, group_kfold

# force_missing is kept for analysis but not fed to detectors: a 0/1 column has zero spread,
# so robust scaling would turn every missing-force weld into an extreme outlier.
META = ["Car Body", "Welding Spot", "Date", "Fault", "force_missing"]
DETECTORS = ("robust_z", "ecod", "isolation_forest")
N_PLANTED = 20
SUMMARY_KEYS = ("auprc", "recall_at_threshold", "fpr_at_threshold", "control_planted_auprc_min",
                "sensitivity_planted_3feat_auprc", "control_auprc_shuffled_labels")


def prepare(x_all: np.ndarray, ref: np.ndarray) -> np.ndarray:
    """Impute with the reference median, then (x - median) / IQR from reference rows only."""
    med = np.nanmedian(x_all[ref], axis=0)
    x = np.where(np.isnan(x_all), med, x_all)
    q1, q3 = np.percentile(x[ref], [25, 75], axis=0)
    return (x - med) / np.where(q3 - q1 > 0, q3 - q1, 1e-6)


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
    raw_dir, results = (Path(cfg["paths"][k]) for k in ("raw", "results"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(raw_dir / "polito"))
    ap.add_argument("--out", default=str(results / "polito_baseline"))
    ap.add_argument("--quantile", type=float, default=0.95)
    a = ap.parse_args()

    out = Path(a.out)
    for old in out.glob("*.json"):  # never mix files from an earlier protocol
        old.unlink()

    raw = polito.load(a.data)
    data_hash = hash_files([Path(a.data) / f"{n}.csv" for n in ("labels", "current", "voltage", "force")])
    df = polito.curve_features(raw)
    feats = [c for c in df.columns if c not in META]
    x_all = df[feats].to_numpy(float)
    y = df["Fault"].to_numpy(int)
    groups = df["Car Body"].to_numpy()
    n0 = len(df)
    lo, hi = np.nanmin(x_all, 0), np.nanmax(x_all, 0)
    y_aug = np.r_[y, np.ones(N_PLANTED, int)]

    summary = {}
    for det in DETECTORS:
        runs, payloads = [], []
        try:
            for seed in cfg["seeds"]:
                rng = np.random.default_rng(seed)
                with timed() as tm:
                    oof = np.full(n0, np.nan)
                    alarm = np.zeros(n0, dtype=bool)
                    ths, ctls, sens = [], [], []
                    for fold, (tr, te) in enumerate(group_kfold(groups, k=5, seed=seed)):
                        assert_no_leak(groups, tr, te)
                        itr, ite = next(group_kfold(groups[tr], k=4, seed=seed))
                        itr, ite = tr[itr], tr[ite]
                        assert_no_leak(groups, itr, ite)
                        fit_rows = itr[y[itr] == 0]
                        cal_rows = ite[y[ite] == 0]
                        src = rng.choice(cal_rows, size=N_PLANTED, replace=False)
                        center = np.nanmedian(x_all[fit_rows], 0)
                        x_aug = np.vstack([x_all, plant_beyond_range(x_all[src], lo, hi, center)])
                        x = prepare(x_aug, fit_rows)
                        model = fit_model(det, seed, cfg, x[fit_rows])
                        th = float(np.quantile(model.score(x[cal_rows]), a.quantile))
                        ctl_idx = np.r_[cal_rows, np.arange(n0, n0 + N_PLANTED)]
                        ctls.append(require(auprc(model.score(x[ctl_idx]), y_aug[ctl_idx]),
                                            f"seed {seed}, outer fold {fold}"))
                        sens.append(planted_outlier_auprc(model.score, x[cal_rows], rng, n_features=3))
                        ths.append(th)
                        oof[te] = model.score(x[te])
                        alarm[te] = oof[te] > th
                    run = {
                        "detector": det, "seed": seed, "auprc": auprc(oof, y),
                        "recall_at_threshold": float(alarm[y == 1].mean()),
                        "fpr_at_threshold": float(alarm[y == 0].mean()),
                        "control_planted_auprc_min": float(min(ctls)),
                        "sensitivity_planted_3feat_auprc": float(np.mean(sens)),
                        "control_auprc_shuffled_labels": auprc(oof, rng.permutation(y)),
                        "base_rate": float(y.mean()), "thresholds_per_fold": ths, **tm,
                    }
                payloads.append((f"{det}_seed{seed}", {
                    "rq": "baseline (Phase 1A, no RQ)",
                    "dataset": "Polito resistance spot welding (CC BY-NC 4.0, research only)",
                    "dataset_sha256": data_hash, "split": "GroupKFold k=5 by car body, seeded",
                    "threshold_rule": f"quantile {a.quantile} of good-weld scores on 1/4 of the training "
                                      "car bodies, same model as test, per outer fold",
                    "n_features": len(feats), "metrics": run,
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
        "rq": "baseline (Phase 1A, no RQ)", "dataset_sha256": data_hash, "n_welds": int(n0),
        "n_faulty": int(y.sum()), "base_rate": float(y.mean()), "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
