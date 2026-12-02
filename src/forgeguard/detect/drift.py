"""Concept-drift watch on detector scores (ADWIN from River).

Drift in normal behaviour (new tool, season, recalibration) should trigger a review of
thresholds, not an alarm. Bosch CNC showed time-period shifts as large as fault effects.
"""

from __future__ import annotations

from collections.abc import Iterable


def drift_points(values: Iterable[float], delta: float = 0.002) -> list[int]:
    from river.drift import ADWIN

    adwin = ADWIN(delta=delta)
    points = []
    for i, v in enumerate(values):
        adwin.update(float(v))
        if adwin.drift_detected:
            points.append(i)
    return points
