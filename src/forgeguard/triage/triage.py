"""Attack / fault / cannot-tell triage (RQ2).

Two parts:

1. A calibrated classifier gives p_attack for a case (Platt scaling = sigmoid calibration).
2. A cost rule picks the decision with the lowest expected cost for the machine's tier:

   * decide "attack": cost (1 - p) x 1           (a fault sent to security)
   * decide "fault":  cost p x cost_ratio         (an attack sent to maintenance: worst)
   * "cannot_tell":   cost review_cost            (a person looks at both sides)

With cost_ratio 50 and review_cost 0.3 (tier R3), "fault" needs p < 0.006 and "attack"
needs p > 0.7; everything between goes to a person. These start values are for the guide.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ATTACK, FAULT, CANNOT_TELL = "attack", "fault", "cannot_tell"


@dataclass(frozen=True)
class CostRule:
    cost_ratio: float = 10.0     # attack-called-fault vs fault-called-attack
    review_cost: float = 0.3

    def decide(self, p_attack: float) -> str:
        costs = {
            ATTACK: (1.0 - p_attack) * 1.0,
            FAULT: p_attack * self.cost_ratio,
            CANNOT_TELL: self.review_cost,
        }
        return min(costs, key=costs.get)

    def decide_many(self, p: np.ndarray) -> np.ndarray:
        return np.array([self.decide(float(x)) for x in p], dtype=object)


class TriageModel:
    """Calibrated attack-vs-fault classifier. LightGBM can replace the base model later."""

    def __init__(self, base: str = "logreg", seed: int = 0):
        if base == "lightgbm":
            from lightgbm import LGBMClassifier

            est = LGBMClassifier(n_estimators=200, learning_rate=0.05, random_state=seed, verbose=-1)
        else:
            est = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000, random_state=seed))
        self.model = CalibratedClassifierCV(est, method="sigmoid", cv=3)

    def fit(self, x: np.ndarray, y_attack: np.ndarray) -> TriageModel:
        self.model.fit(x, y_attack)
        return self

    def p_attack(self, x: np.ndarray) -> np.ndarray:
        return self.model.predict_proba(x)[:, 1]


def selective_risk(decisions: np.ndarray, y_attack: np.ndarray) -> dict[str, float]:
    """Coverage and error rate on the cases the system decided (for RQ2)."""
    decided = decisions != CANNOT_TELL
    coverage = float(decided.mean()) if len(decisions) else 0.0
    if decided.sum() == 0:
        return {"coverage": coverage, "error_on_decided": 0.0, "attacks_called_fault": 0}
    pred_attack = decisions[decided] == ATTACK
    truth = y_attack[decided].astype(bool)
    return {
        "coverage": coverage,
        "error_on_decided": float((pred_attack != truth).mean()),
        "attacks_called_fault": int((truth & ~pred_attack).sum()),
    }
