"""Metrics for rare events at a fixed false-alarm budget.

Report AUPRC (average precision) and event-level numbers; never AUROC alone.
"""

from __future__ import annotations

import numpy as np
from sklearn.metrics import average_precision_score

from forgeguard.detect.threshold import alarm_cases


def label_events(y: np.ndarray) -> list[tuple[int, int]]:
    """(start, end) index of each labelled event (end inclusive)."""
    y = np.asarray(y).astype(int)
    d = np.diff(np.concatenate([[0], y, [0]]))
    starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1) - 1
    return list(zip(starts.tolist(), ends.tolist(), strict=True))


def event_metrics(
    scores: np.ndarray, y: np.ndarray, t_s: np.ndarray, threshold: float, merge_gap_s: float = 60.0
) -> dict[str, float]:
    alarm = scores > threshold
    events = label_events(y)
    cases = alarm_cases(alarm, t_s, merge_gap_s)
    detected, delays = 0, []
    for s, e in events:
        hit = np.flatnonzero(alarm[s : e + 1])
        if hit.size:
            detected += 1
            delays.append(float(t_s[s + hit[0]] - t_s[s]))
    false_cases = sum(1 for cs, ce in cases if not np.asarray(y)[cs : ce + 1].any())
    days = max((t_s[-1] - t_s[0]) / 86400.0, 1e-9)
    return {
        "events": len(events),
        "events_detected": detected,
        "event_recall": detected / len(events) if events else float("nan"),
        "median_delay_s": float(np.median(delays)) if delays else float("nan"),
        "cases": len(cases),
        "false_cases": false_cases,
        "false_cases_per_day": false_cases / days,
    }


def auprc(scores: np.ndarray, y: np.ndarray) -> float:
    return float(average_precision_score(np.asarray(y).astype(int), scores))


def mean_ci95(values: list[float]) -> dict[str, float]:
    """Mean and 95% CI (t-interval) over seeds."""
    v = np.asarray(values, float)
    n = len(v)
    if n < 2:
        return {"mean": float(v.mean()) if n else float("nan"), "ci95": float("nan"), "n": n}
    t975 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 7: 2.447, 8: 2.365, 9: 2.306, 10: 2.262}
    half = t975.get(n, 1.96) * v.std(ddof=1) / np.sqrt(n)
    return {"mean": float(v.mean()), "ci95": float(half), "n": n}


def run_level_metrics(scores: np.ndarray, y: np.ndarray, threshold: float) -> dict[str, float]:
    """For datasets of separate runs or welds (Bosch CNC, Polito), not time series.

    The threshold is fixed beforehand from training normal runs; recall and false-positive
    rate are measured on the test runs.
    """
    y = np.asarray(y).astype(int)
    alarm = np.asarray(scores) > threshold
    pos, neg = y == 1, y == 0
    return {
        "n_test": int(len(y)),
        "n_test_bad": int(pos.sum()),
        "auprc": auprc(scores, y) if pos.any() else float("nan"),
        "recall_at_threshold": float(alarm[pos].mean()) if pos.any() else float("nan"),
        "fpr_at_threshold": float(alarm[neg].mean()) if neg.any() else float("nan"),
        "base_rate": float(pos.mean()),
    }
