"""Controls that can fail, for every experiment (testing rule: a check must be able to fail).

End-to-end control (used by the baselines): ``plant_beyond_range`` makes raw-feature rows that
lie outside the range of every real row in every feature. The experiment appends them to its
table with a fault label, runs them through its own imputation, scaling, scoring and label
indexing, and calls ``require`` on their AUPRC against calibration normal rows. It fails if
scores are constant, if rows and labels are misaligned, or if a scaling step hides the planted
values. It does not show that a detector was fitted well: any sensible score finds rows this
extreme. ``planted_outlier_auprc(..., n_features=3)`` is a sensitivity number, not a gate.

History (3 Dec 2026): the first gate (+8 IQR on 3 scaled features) measured sensitivity, not
the pipeline; the second (+8 or beyond-range in scaled space) could not see scaling or
label-alignment faults because it worked on already scaled rows. Both were replaced.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from forgeguard.eval.metrics import auprc


class ControlFailed(Exception):
    pass


def plant_beyond_range(
    rows: np.ndarray, lo: np.ndarray, hi: np.ndarray, center: np.ndarray
) -> np.ndarray:
    """Raw-feature outliers for an end-to-end control: each value goes to ``hi + (hi - lo)``
    if it lies at or above ``center``, else to ``lo - (hi - lo)`` (missing values go high).
    ``lo``/``hi`` are the column min/max of the whole table, so planted rows lie outside the
    range of every real row in every feature, before any scaling."""
    rows = np.asarray(rows, float)
    span = np.where(hi > lo, hi - lo, 1.0)
    up = ~(rows < center)  # NaN compares False, so missing values go high
    return np.where(up, hi + span, lo - span)


def require(value: float, what: str, min_auprc: float = 0.9) -> float:
    """Raise ``ControlFailed`` unless ``value`` >= ``min_auprc``."""
    if not value >= min_auprc:
        raise ControlFailed(f"{what}: planted outliers ranked with AUPRC {value:.3f} < {min_auprc}")
    return value


def planted_outlier_auprc(
    score: Callable[[np.ndarray], np.ndarray],
    x_normal: np.ndarray,
    rng: np.random.Generator,
    n: int = 20,
    shift: float = 8.0,
    n_features: int | None = None,
    beyond_range: bool = False,
) -> float:
    """Copy ``n`` normal rows and change ``n_features`` random columns (all if None):

    * ``beyond_range=False``: move each value ``shift`` scaled units further from the median (0);
    * ``beyond_range=True``: put each value at +-(largest |value| of that column + ``shift``),
      on the side it already lies, i.e. outside the range of every normal row.

    Returns the AUPRC of planted vs normal rows."""
    x_normal = np.asarray(x_normal, float)
    d = x_normal.shape[1]
    k = d if n_features is None else min(n_features, d)
    edge = np.abs(x_normal).max(axis=0) + shift
    rows = rng.choice(len(x_normal), size=min(n, len(x_normal)), replace=False)
    planted = x_normal[rows].copy()
    for i in range(len(planted)):
        cols = rng.choice(d, size=k, replace=False)
        side = np.where(planted[i, cols] < 0, -1.0, 1.0)
        planted[i, cols] = side * edge[cols] if beyond_range else planted[i, cols] + side * shift
    s = np.concatenate([score(x_normal), score(planted)])
    y = np.concatenate([np.zeros(len(x_normal)), np.ones(len(planted))])
    return auprc(s, y)
