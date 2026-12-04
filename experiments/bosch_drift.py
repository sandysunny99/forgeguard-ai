"""Bosch CNC: does an ADWIN drift watch on detector scores find the period changes? (plan 1A.8, no RQ)

Protocol (fixed 4 Dec 2026 before any result of this script was seen):
* model, features and 2019 fit/calibration split exactly as experiments/bosch_baseline.py;
* stream per machine: every run not used to fit the model (2019 calibration runs and all
  2020-2021 runs, good and bad, no labels used), ordered by period and then file (file order is
  assumed to be time order); value = log(1 + score);
* ADWIN (river 0.27, delta 0.002, detect/drift.py) on each stream;
* a period start is *hit* if a detection falls in the next 50 runs (or before the next period
  starts); delay = runs from the period start to that detection; detections that hit no period
  start are *false*;
* comparison (not a gate): the same watch on the values shuffled within each period, which
  keeps each period's level but removes any order inside it; its false detections show how many
  of the real stream's false detections come from changes inside a period. The code itself is
  gated by tests/test_drift.py (finds a planted shift; quiet on stationary streams);
* 5 seeds (Isolation Forest and the shuffle vary; robust z and ECOD scores do not).

Usage: python experiments/bosch_drift.py
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from bosch_baseline import META, calibration_split, fit_model, load_features

from forgeguard.config import load_config
from forgeguard.data.bosch_cnc import period_order
from forgeguard.detect.drift import drift_points, match_detections
from forgeguard.detect.scaling import robust_scale_by_group
from forgeguard.eval.metrics import mean_ci95
from forgeguard.eval.runner import save_result, timed

DETECTORS = ("robust_z", "ecod", "isolation_forest")
WINDOW, DELTA = 50, 0.002


def main() -> None:
    cfg = load_config("light")
    raw, processed, results = (Path(cfg["paths"][k]) for k in ("raw", "processed", "results"))
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(raw / "bosch_cnc"))
    ap.add_argument("--features", default=str(processed / "bosch_features.parquet"))
    ap.add_argument("--out", default=str(results / "bosch_drift"))
    a = ap.parse_args()
    out = Path(a.out)
    for old in out.glob("*.json"):
        old.unlink()

    df, fingerprint = load_features(Path(a.root), Path(a.features))
    feats = [c for c in df.columns if c not in META]
    train_periods = sorted({p for p in df["period"] if p.endswith("2019")}, key=period_order)
    fit_rows, _ = calibration_split(df, train_periods)
    keys = [df["machine"] + "/" + df["op"], df["machine"]]
    x = robust_scale_by_group(df[feats], fit_rows, keys).to_numpy()
    df = df.assign(rank=df["period"].map(lambda p: period_order(p)))

    summary = {}
    for det in DETECTORS:
        runs = []
        for seed in cfg["seeds"]:
            rng = np.random.default_rng(seed)
            with timed() as tm:
                model = fit_model(det, seed, cfg, x[fit_rows])
                per_machine = {}
                tot = {"n_boundaries": 0, "n_hit": 0, "n_false": 0, "delays": [], "n_false_shuffled": 0}
                for machine, grp in df[~fit_rows].groupby("machine"):
                    grp = grp.sort_values(["rank", "file"])
                    v = np.log1p(model.score(x[grp.index.to_numpy()]))
                    per = grp["period"].to_numpy()
                    bounds = [i for i in range(1, len(per)) if per[i] != per[i - 1]]
                    r = match_detections(drift_points(v, DELTA), bounds, WINDOW)
                    v_shuf = v.copy()
                    for p in np.unique(per):
                        idx = np.flatnonzero(per == p)
                        v_shuf[idx] = v[rng.permutation(idx)]
                    r_shuf = match_detections(drift_points(v_shuf, DELTA), bounds, WINDOW)
                    r["n_false_shuffled_within_period"] = r_shuf["n_false"]
                    r["period_starts"] = {per[b]: int(b) for b in bounds}
                    per_machine[machine] = r
                    for k in ("n_boundaries", "n_hit", "n_false"):
                        tot[k] += r[k]
                    tot["delays"] += r["delays"]
                    tot["n_false_shuffled"] += r_shuf["n_false"]
            run = {"detector": det, "seed": seed, "n_boundaries": tot["n_boundaries"],
                   "hit_rate": tot["n_hit"] / tot["n_boundaries"],
                   "median_delay_runs": float(np.median(tot["delays"])) if tot["delays"] else float("nan"),
                   "n_false": tot["n_false"], "n_false_shuffled_within_period": tot["n_false_shuffled"], **tm}
            save_result(out, f"{det}_seed{seed}", {
                "rq": "plan task 1A.8 (Phase 1A, no RQ)", "dataset": "Bosch CNC (boschresearch/CNC_Machining)",
                "dataset_fingerprint": fingerprint,
                "protocol": {"delta": DELTA, "window_runs": WINDOW, "value": "log1p(score)",
                             "stream": "per machine, runs not used for fitting, period then file order"},
                "metrics": run, "per_machine": per_machine})
            runs.append(run)
        summary[det] = {k: mean_ci95([r[k] for r in runs]) for k in
                        ("hit_rate", "median_delay_runs", "n_false", "n_false_shuffled_within_period")}
        summary[det]["n_boundaries"] = runs[0]["n_boundaries"]
    path = save_result(out, "summary", {"rq": "plan task 1A.8 (Phase 1A, no RQ)",
                                        "dataset_fingerprint": fingerprint, "summary": summary})
    print(path.read_text())


if __name__ == "__main__":
    main()
