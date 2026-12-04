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


def match_detections(points: list[int], boundaries: list[int], window: int) -> dict:
    """Score drift detections against known change points (e.g. period starts).

    A boundary is *hit* if a detection falls in ``[b, b + window)`` (or before the next boundary,
    whichever is first); its delay is the first such detection minus ``b``. Every detection
    that hits no boundary is *false*."""
    bounds = sorted(boundaries)
    hits, delays, used = [], [], set()
    for k, b in enumerate(bounds):
        end = min(b + window, bounds[k + 1] if k + 1 < len(bounds) else b + window)
        inside = [p for p in points if b <= p < end]
        hits.append(bool(inside))
        if inside:
            delays.append(inside[0] - b)
            used.update(inside)
    false = [p for p in points if p not in used]
    return {"n_boundaries": len(bounds), "n_hit": int(sum(hits)), "delays": delays,
            "n_detections": len(points), "n_false": len(false), "false_points": false}
