"""ADWIN drift watch: finds a mean shift, stays quiet on a stationary stream, scores detections."""

import numpy as np

from forgeguard.detect.drift import drift_points, match_detections


def test_adwin_finds_a_mean_shift_soon_after_it_starts():
    rng = np.random.default_rng(0)
    x = np.r_[rng.normal(0, 1, 2000), rng.normal(1.5, 1, 1000)]
    pts = drift_points(x)
    after = [p for p in pts if p >= 2000]
    assert after and after[0] - 2000 < 200


def test_adwin_quiet_on_a_stationary_stream():
    # control: the same detector on a stream with no change raises nothing
    for seed in range(5):
        x = np.random.default_rng(seed).normal(0, 1, 3000)
        assert drift_points(x) == []


def test_match_detections_hits_delays_and_false():
    r = match_detections(points=[5, 103, 130, 400], boundaries=[100, 300], window=50)
    assert r["n_hit"] == 1 and r["delays"] == [3]          # 103 hits 100; 130 also inside, not false
    assert r["false_points"] == [5, 400] and r["n_false"] == 2
    # a detection after the next boundary belongs to that boundary, not the earlier one
    r2 = match_detections(points=[320], boundaries=[300, 310], window=50)
    assert r2["n_hit"] == 1 and r2["delays"] == [10]
