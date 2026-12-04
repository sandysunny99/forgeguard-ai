"""Per-period recalibration: reset thresholds (and optionally scaling) when a new period starts.

At the start of a new period (after maintenance, a season, a new tool) the first runs of each
group are used, without labels, to set that group's threshold; only later runs are scored.
This module never lets a recalibration run be scored, and never reads labels.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def recal_split(groups: pd.Series, order: pd.Series, frac: float = 0.2, min_n: int = 5) -> np.ndarray:
    """Boolean mask of recalibration rows: in each group, the first ``max(min_n, frac * n)`` rows
    by ``order``. A group with no more than ``min_n`` rows is all recalibration (nothing scored)."""
    groups = pd.Series(np.asarray(groups), index=range(len(groups)))
    order = pd.Series(np.asarray(order), index=groups.index)
    mask = np.zeros(len(groups), dtype=bool)
    for idx in groups.groupby(groups).groups.values():
        rows = order.loc[idx].sort_values(kind="stable").index.to_numpy()
        k = max(min_n, int(np.ceil(frac * len(rows))))
        mask[rows[:k]] = True
    return mask


def thresholds_per_group(
    scores: np.ndarray, groups: pd.Series, recal: np.ndarray, quantile: float, fallback: float, min_n: int = 5
) -> np.ndarray:
    """Per-row threshold: the ``quantile`` of the group's recalibration scores, or ``fallback``
    when the group has fewer than ``min_n`` recalibration rows."""
    scores = np.asarray(scores, float)
    groups = np.asarray(groups)
    recal = np.asarray(recal, dtype=bool)
    th = np.full(len(scores), float(fallback))
    for g in np.unique(groups):
        in_g = groups == g
        ref = scores[in_g & recal]
        if len(ref) >= min_n:
            th[in_g] = np.quantile(ref, quantile)
    return th


def check_disjoint(recal: np.ndarray, scored: np.ndarray) -> None:
    """Raise if any row is both a recalibration row and a scored row."""
    both = np.asarray(recal, bool) & np.asarray(scored, bool)
    if both.any():
        raise ValueError(f"{int(both.sum())} rows are used to recalibrate and are also scored")
