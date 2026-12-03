"""Light baseline detectors. Fit on normal training data only.

All detectors return a score where higher means more anomalous.
"""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler


class RobustZ:
    """Max absolute robust z-score over columns, with a floor on the spread.

    The floor matters: a near-constant point (HAI P1_PCV02D) gives huge z-scores on tiny
    moves otherwise.
    """

    name = "robust_z"

    def __init__(self, std_floor: float = 1e-3):
        self.std_floor = std_floor

    def fit(self, x: np.ndarray) -> RobustZ:
        self.med_ = np.nanmedian(x, axis=0)
        mad = np.nanmedian(np.abs(x - self.med_), axis=0) * 1.4826
        self.scale_ = np.maximum(mad, self.std_floor)
        return self

    def score(self, x: np.ndarray) -> np.ndarray:
        return np.nanmax(np.abs((x - self.med_) / self.scale_), axis=1)


class IForest:
    name = "isolation_forest"

    def __init__(self, n_estimators: int = 200, max_samples: int = 4096, seed: int = 0):
        self.model = IsolationForest(
            n_estimators=n_estimators, max_samples=max_samples, random_state=seed, n_jobs=-1
        )
        self.scaler = StandardScaler()

    def fit(self, x: np.ndarray) -> IForest:
        self.model.fit(self.scaler.fit_transform(x))
        return self

    def score(self, x: np.ndarray) -> np.ndarray:
        return -self.model.score_samples(self.scaler.transform(x))


class ECODDetector:
    """ECOD (Li et al., TKDE 2022): sum over features of the larger tail -log probability.

    Each row is scored against the training ECDF only, so a row's score does not depend on
    the other rows scored with it. (pyod's ``ECOD.decision_function`` rebuilds the ECDF from
    the training rows plus the whole scored batch, so test rows shaped their own scores.)
    With +1 smoothing this equals pyod's score for a batch of one row.
    """

    name = "ecod"

    def __init__(self, seed: int = 0):  # deterministic; seed kept for a uniform API
        self.seed = seed

    def fit(self, x: np.ndarray) -> ECODDetector:
        self.sorted_ = np.sort(np.asarray(x, float), axis=0)
        return self

    def score(self, x: np.ndarray) -> np.ndarray:
        x = np.asarray(x, float)
        n = self.sorted_.shape[0]
        left = np.empty_like(x)
        right = np.empty_like(x)
        for j in range(x.shape[1]):
            col = self.sorted_[:, j]
            left[:, j] = np.searchsorted(col, x[:, j], side="right")        # train <= x
            right[:, j] = n - np.searchsorted(col, x[:, j], side="left")    # train >= x
        u_l = -np.log((left + 1) / (n + 1))
        u_r = -np.log((right + 1) / (n + 1))
        return np.maximum(u_l, u_r).sum(axis=1)


def make(name: str, seed: int = 0, **kw):
    if name == "robust_z":
        return RobustZ(**kw)
    if name == "isolation_forest":
        return IForest(seed=seed, **kw)
    if name == "ecod":
        return ECODDetector(seed=seed)
    raise ValueError(f"unknown detector {name}")
