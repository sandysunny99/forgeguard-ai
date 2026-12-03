"""Controls that can fail, for every experiment (testing rule: a check must be able to fail).

``planted_outlier_check`` plants gross outliers (outside the normal range in every feature)
among held-out normal rows and requires the fitted detector to rank them on top. If scores and rows are misaligned,
the scaler is broken, or the detector returns constants, it raises ``ControlFailed``.

History: the first version shifted only 3 random features. On Polito (18 heavy-tailed
features) every detector missed those even on its own fit rows, so it measured detector
sensitivity, not the pipeline. That number is now recorded separately
(``planted_outlier_auprc(..., n_features=3)``) and is not a gate. The second version added
+8 to every feature; on heavy-tailed Bosch features that moved negative outliers towards the
median, and good runs with tails past 8 IQR outranked the planted rows. The gate now places
planted values outside the range of every normal row, whatever the tails.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np

from forgeguard.eval.metrics import auprc


class ControlFailed(Exception):
    pass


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


def planted_outlier_check(
    score: Callable[[np.ndarray], np.ndarray],
    x_normal: np.ndarray,
    rng: np.random.Generator,
    min_auprc: float = 0.9,
) -> float:
    """Pipeline gate: rows outside the normal range in every feature must rank on top
    (AUPRC >= ``min_auprc``), else ``ControlFailed``. This tests the pipeline (row alignment,
    scaling, non-constant scores), not how sensitive a detector is to small faults; use
    ``planted_outlier_auprc(..., n_features=3)`` for that."""
    value = planted_outlier_auprc(score, x_normal, rng, beyond_range=True)
    if not value >= min_auprc:
        raise ControlFailed(f"planted outliers ranked with AUPRC {value:.3f} < {min_auprc}")
    return value
