"""Alarm cases and the fixed false-alarm budget.

A "case" is a run of alarm points where gaps are shorter than ``merge_gap_s``. The
budget (default: at most 1 false case per machine per day) is fixed *before* looking at
test results, and the threshold is chosen on held-out normal data only.
"""

from __future__ import annotations

import numpy as np


def alarm_cases(alarm: np.ndarray, t_s: np.ndarray, merge_gap_s: float = 60.0) -> list[tuple[int, int]]:
    """Return (start_idx, end_idx) of each case (end inclusive)."""
    idx = np.flatnonzero(alarm)
    if idx.size == 0:
        return []
    cases = []
    start = prev = idx[0]
    for i in idx[1:]:
        if t_s[i] - t_s[prev] > merge_gap_s:
            cases.append((int(start), int(prev)))
            start = i
        prev = i
    cases.append((int(start), int(prev)))
    return cases


def cases_per_day(alarm: np.ndarray, t_s: np.ndarray, merge_gap_s: float = 60.0) -> float:
    days = max((t_s[-1] - t_s[0]) / 86400.0, 1e-9)
    return len(alarm_cases(alarm, t_s, merge_gap_s)) / days


def threshold_for_budget(
    scores_normal: np.ndarray,
    t_s: np.ndarray,
    budget_per_day: float = 1.0,
    merge_gap_s: float = 60.0,
) -> float:
    """Lowest threshold whose case rate on normal data is within the budget.

    Binary search over the sorted unique scores. Case counts are almost, not strictly,
    monotone in the threshold (removing a point can split a case), so the result is
    re-checked and nudged upward if needed.
    """
    cand = np.unique(scores_normal)
    lo, hi = 0, len(cand) - 1
    best = cand[-1] + 1e-9
    while lo <= hi:
        mid = (lo + hi) // 2
        th = cand[mid]
        if cases_per_day(scores_normal > th, t_s, merge_gap_s) <= budget_per_day:
            best, hi = th, mid - 1
        else:
            lo = mid + 1
    k = int(np.searchsorted(cand, best))
    while k < len(cand) and cases_per_day(scores_normal > cand[k], t_s, merge_gap_s) > budget_per_day:
        k += 1
    return float(cand[k]) if k < len(cand) else float(cand[-1] + 1e-9)
