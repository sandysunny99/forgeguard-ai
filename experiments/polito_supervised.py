"""Polito spot welding: curve-shape features and supervised models across car bodies (plan 1A.7, no RQ).

Data: smartdatapolito/resistance_spot_welding_dataset (CC BY-NC 4.0, research use only).

Protocol (fixed 4 Dec 2026 before any result of this script was seen):
* feature sets: "summary" (the 18 curve statistics of polito_baseline.py) and "summary+shape"
  (plus data.polito.shape_features: timing, plateau, thirds, roughness, dynamic resistance);
* splits exactly as polito_baseline.py: per seed, 5 outer folds by car body; inside each outer
  training part a 3:1 car-body split into fit and calibration parts; the model is trained on the
  fit part, the threshold is the 95th percentile of its scores on calibration *good* welds
  (5% false alarms per good weld), and the same model scores the test fold;
* models: supervised logistic regression (median impute, standard scale, balanced classes) and
  gradient boosting (sklearn HistGradientBoosting, balanced classes, native missing values) on
  both feature sets; unsupervised ECOD and Isolation Forest on summary+shape for comparison
  with the summary-only table in DATA_NOTES;
* controls: supervised models are also trained on shuffled fit labels; their pooled test AUPRC
  must stay below base rate + 0.05, or the model is recorded as control_failed (catches label
  leakage through features or groups). Unsupervised models use the end-to-end planted control
  of polito_baseline.py;
* 5 seeds.

Usage: python experiments/polito_supervised.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from polito_baseline import META, N_PLANTED, fit_model, prepare
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from forgeguard.config import load_config
from forgeguard.data import polito
from forgeguard.data.registry import hash_files
from forgeguard.eval.controls import ControlFailed, plant_beyond_range, require
from forgeguard.eval.metrics import auprc, mean_ci95
from forgeguard.eval.runner import save_result, timed
from forgeguard.eval.splits import assert_no_leak, group_kfold

RUNS = [("logreg", "summary"), ("logreg", "summary+shape"), ("hgb", "summary"), ("hgb", "summary+shape"),
        ("ecod", "summary+shape"), ("isolation_forest", "summary+shape")]
SUPERVISED = {"logreg", "hgb"}
SHUFFLE_MARGIN = 0.05


def make_clf(name: str, seed: int):
    if name == "logreg":
        return make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                             LogisticRegression(class_weight="balanced", max_iter=5000))
    return HistGradientBoostingClassifier(class_weight="balanced", max_iter=200, learning_rate=0.05,
                                          max_leaf_nodes=15, random_state=seed)


def main() -> None:
    cfg = load_config("light")
    raw_dir, results = (Path(cfg["paths"][k]) for k in ("raw", "results"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(raw_dir / "polito"))
    ap.add_argument("--out", default=str(results / "polito_supervised"))
    ap.add_argument("--quantile", type=float, default=0.95)
    a = ap.parse_args()
    out = Path(a.out)
    for old in out.glob("*.json"):
        old.unlink()

    raw = polito.load(a.data)
    data_hash = hash_files([Path(a.data) / f"{n}.csv" for n in ("labels", "current", "voltage", "force")])
    base = polito.curve_features(raw)
    shape = polito.shape_features(raw)
    summary_cols = [c for c in base.columns if c not in META]
    feature_sets = {"summary": summary_cols, "summary+shape": summary_cols + list(shape.columns)}
    table = pd.concat([base, shape], axis=1)
    y = table["Fault"].to_numpy(int)
    groups = table["Car Body"].to_numpy()
    n0 = len(table)
    base_rate = float(y.mean())

    summary = {}
    for model_name, fset in RUNS:
        tag = f"{model_name}__{fset}"
        x_all = table[feature_sets[fset]].to_numpy(float)
        lo, hi = np.nanmin(x_all, 0), np.nanmax(x_all, 0)
        y_aug = np.r_[y, np.ones(N_PLANTED, int)]
        runs, payloads = [], []
        try:
            for seed in cfg["seeds"]:
                rng = np.random.default_rng(seed)
                with timed() as tm:
                    oof, oof_shuf = np.full(n0, np.nan), np.full(n0, np.nan)
                    alarm = np.zeros(n0, dtype=bool)
                    ctls = []
                    for fold, (tr, te) in enumerate(group_kfold(groups, k=5, seed=seed)):
                        assert_no_leak(groups, tr, te)
                        itr, ite = next(group_kfold(groups[tr], k=4, seed=seed))
                        fit_rows, cal_part = tr[itr], tr[ite]
                        assert_no_leak(groups, fit_rows, cal_part)
                        cal_good = cal_part[y[cal_part] == 0]
                        if model_name in SUPERVISED:
                            clf = make_clf(model_name, seed).fit(x_all[fit_rows], y[fit_rows])
                            score = lambda z, c=clf: c.predict_proba(z)[:, 1]  # noqa: E731
                            th = float(np.quantile(score(x_all[cal_good]), a.quantile))
                            oof[te] = score(x_all[te])
                            shuf = make_clf(model_name, seed).fit(x_all[fit_rows], rng.permutation(y[fit_rows]))
                            oof_shuf[te] = shuf.predict_proba(x_all[te])[:, 1]
                        else:
                            fit_good = fit_rows[y[fit_rows] == 0]
                            src = rng.choice(cal_good, size=N_PLANTED, replace=False)
                            center = np.nanmedian(x_all[fit_good], 0)
                            x = prepare(np.vstack([x_all, plant_beyond_range(x_all[src], lo, hi, center)]), fit_good)
                            model = fit_model(model_name, seed, cfg, x[fit_good])
                            th = float(np.quantile(model.score(x[cal_good]), a.quantile))
                            ctl_idx = np.r_[cal_good, np.arange(n0, n0 + N_PLANTED)]
                            ctls.append(require(auprc(model.score(x[ctl_idx]), y_aug[ctl_idx]),
                                                f"seed {seed}, outer fold {fold}"))
                            oof[te] = model.score(x[te])
                        alarm[te] = oof[te] > th
                    run = {"model": model_name, "features": fset, "seed": seed, "auprc": auprc(oof, y),
                           "recall_at_threshold": float(alarm[y == 1].mean()),
                           "fpr_at_threshold": float(alarm[y == 0].mean()),
                           "control_auprc_shuffled_eval_labels": auprc(oof, rng.permutation(y)),
                           "base_rate": base_rate, **tm}
                    if model_name in SUPERVISED:
                        run["control_shuffled_train_auprc"] = auprc(oof_shuf, y)
                        shuffled = run["control_shuffled_train_auprc"]
                        if not shuffled < base_rate + SHUFFLE_MARGIN:
                            raise ControlFailed(f"seed {seed}: trained on shuffled labels, AUPRC {shuffled:.3f} "
                                                f">= base rate + {SHUFFLE_MARGIN}")
                    else:
                        run["control_planted_auprc_min"] = float(min(ctls))
                payloads.append((f"{tag}_seed{seed}", {
                    "rq": "plan task 1A.7 (Phase 1A, no RQ)",
                    "dataset": "Polito resistance spot welding (CC BY-NC 4.0, research only)",
                    "dataset_sha256": data_hash, "features": feature_sets[fset],
                    "split": "GroupKFold k=5 by car body, seeded; 3:1 fit/calibration car-body split inside",
                    "threshold_rule": f"quantile {a.quantile} of calibration good-weld scores, same model as test",
                    "metrics": run,
                }))
                runs.append(run)
        except ControlFailed as e:
            summary[tag] = {"status": "control_failed", "reason": str(e)}
            save_result(out, f"{tag}_control_failed", {"rq": "plan task 1A.7 (Phase 1A, no RQ)", **summary[tag]})
            continue
        for name, payload in payloads:
            save_result(out, name, payload)
        keys = ["auprc", "recall_at_threshold", "fpr_at_threshold", "control_auprc_shuffled_eval_labels"]
        keys += ["control_shuffled_train_auprc"] if model_name in SUPERVISED else ["control_planted_auprc_min"]
        summary[tag] = {"status": "ok"} | {k: mean_ci95([r[k] for r in runs]) for k in keys}
    path = save_result(out, "summary", {
        "rq": "plan task 1A.7 (Phase 1A, no RQ)", "dataset_sha256": data_hash, "n_welds": int(n0),
        "n_faulty": int(y.sum()), "base_rate": base_rate,
        "n_features": {k: len(v) for k, v in feature_sets.items()}, "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
