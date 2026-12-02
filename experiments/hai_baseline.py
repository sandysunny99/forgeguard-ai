"""Smoke run: light baseline detectors on HAI 21.03 at a fixed false-alarm budget.

RQ: none directly. This checks the detection + budget + metrics pipeline on real attack
data before the car-plant work. HAI has attacks only, no faults, so it says nothing about
attack-vs-fault attribution.

Protocol (fixed before looking at test results):
* fit on the first 80% of train1 (normal only); pick the threshold on the last 20% so the
  rate is at most 1 false case per day (HAI is one plant, so "per machine" = per plant);
* score test1 (12 h, 5 attacks); report AUPRC and event-level numbers;
* seeds 0-4. Isolation Forest depends on the seed; robust z and ECOD do not;
* failure control: the same scores against shuffled labels must give AUPRC near the base rate.

Usage: python experiments/hai_baseline.py --train data/raw/hai/hai-21.03_train1.csv.gz \
           --test data/raw/hai/hai-21.03_test1.csv.gz --out results/hai_baseline
"""

from __future__ import annotations

import argparse

import numpy as np

from forgeguard.config import load_config
from forgeguard.data import hai
from forgeguard.data.registry import hash_files
from forgeguard.detect.baselines import make
from forgeguard.detect.threshold import threshold_for_budget
from forgeguard.eval.metrics import auprc, event_metrics, mean_ci95
from forgeguard.eval.runner import save_result, timed


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train", required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--out", default="results/hai_baseline")
    ap.add_argument("--config", default="light")
    ap.add_argument("--detectors", default="robust_z,ecod,isolation_forest")
    a = ap.parse_args()
    cfg = load_config(a.config)
    budget = cfg["budget"]["false_cases_per_machine_per_day"]
    gap = cfg["budget"]["merge_gap_s"]

    train, test = hai.load(a.train), hai.load(a.test)
    cols = hai.non_constant(train)
    data_hash = hash_files([a.train, a.test])
    n_fit = int(len(train) * 0.8)
    x_fit = train[cols].to_numpy(float)[:n_fit]
    x_cal = train[cols].to_numpy(float)[n_fit:]
    t_cal = (train["time"].iloc[n_fit:] - train["time"].iloc[n_fit]).dt.total_seconds().to_numpy()
    x_te = test[cols].to_numpy(float)
    t_te = (test["time"] - test["time"].iloc[0]).dt.total_seconds().to_numpy()
    y_te = hai.labels(test).to_numpy()

    summary = {}
    for det in a.detectors.split(","):
        runs = []
        for seed in cfg["seeds"]:
            with timed() as tm:
                kw = {"std_floor": cfg["detectors"]["robust_z"]["std_floor"]} if det == "robust_z" else {}
                if det == "isolation_forest":
                    kw = cfg["detectors"]["isolation_forest"]
                model = make(det, seed=seed, **kw).fit(x_fit)
                s_cal, s_te = model.score(x_cal), model.score(x_te)
                th = threshold_for_budget(s_cal, t_cal, budget, gap)
                em = event_metrics(s_te, y_te, t_te, th, gap)
                ap_te = auprc(s_te, y_te)
                rng = np.random.default_rng(seed)
                ap_shuf = auprc(s_te, rng.permutation(y_te))
            run = {
                "detector": det, "seed": seed, "threshold": th, "auprc": ap_te,
                "control_auprc_shuffled_labels": ap_shuf, "base_rate": float(y_te.mean()),
                **em, **tm,
            }
            save_result(a.out, f"{det}_seed{seed}", {
                "rq": "smoke (pipeline check, no RQ)", "dataset": "hai-21.03 train1/test1",
                "dataset_sha256": data_hash, "config": a.config, "n_features": len(cols),
                "budget_false_cases_per_day": budget, "merge_gap_s": gap, "metrics": run,
            })
            runs.append(run)
        summary[det] = {k: mean_ci95([r[k] for r in runs]) for k in
                        ("auprc", "event_recall", "events_detected", "false_cases",
                         "false_cases_per_day", "median_delay_s", "control_auprc_shuffled_labels",
                         "runtime_s")}
    path = save_result(a.out, "summary", {"dataset_sha256": data_hash, "summary": summary,
                                          "base_rate": float(y_te.mean()), "n_features": len(cols)})
    print(path.read_text())


if __name__ == "__main__":
    main()
