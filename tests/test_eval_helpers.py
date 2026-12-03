"""Tests for per-group scaling, the planted-outlier control and run-level metrics."""

import numpy as np
import pandas as pd
import pytest

from forgeguard.detect.baselines import make
from forgeguard.detect.scaling import robust_scale_by_group
from forgeguard.eval.controls import ControlFailed, plant_beyond_range, planted_outlier_auprc, require
from forgeguard.eval.metrics import auprc, run_level_metrics


def test_scaling_uses_reference_rows_only():
    x = pd.DataFrame({"a": [1.0, 2.0, 3.0, 4.0, 5.0, 1000.0]})
    ref = np.array([1, 1, 1, 1, 1, 0], bool)
    out = robust_scale_by_group(x, ref, [pd.Series(["g"] * 6)])
    # median 3, IQR 2 from the 5 reference rows; the non-reference outlier does not move them
    assert out["a"].iloc[2] == 0.0 and out["a"].iloc[4] == 1.0
    assert out["a"].iloc[5] == pytest.approx((1000 - 3) / 2)


def test_scaling_falls_back_to_coarser_key():
    # group B has 1 reference row (< min_ref) so it must use machine-level stats
    op = pd.Series(["A"] * 6 + ["B"] * 2)
    machine = pd.Series(["M"] * 8)
    x = pd.DataFrame({"a": [0.0, 1, 2, 3, 4, 5, 100, 100]})
    ref = np.array([1, 1, 1, 1, 1, 1, 1, 0], bool)
    out = robust_scale_by_group(x, ref, [op, machine])
    assert out["a"].iloc[0] == pytest.approx((0 - 2.5) / 2.5)    # group A: median 2.5, IQR 2.5
    machine_med = np.median([0, 1, 2, 3, 4, 5, 100])
    q1, q3 = np.percentile([0, 1, 2, 3, 4, 5, 100], [25, 75])
    assert out["a"].iloc[7] == pytest.approx((100 - machine_med) / (q3 - q1))
    assert not out.isna().any().any()


def _end_to_end(label_offset=0, constant=False):
    """Mini version of the baselines' control: plant raw rows, scale, score, index labels."""
    rng = np.random.default_rng(0)
    raw = pd.DataFrame(rng.normal(size=(300, 4)) * [1, 10, 100, 0.01], columns=list("abcd"))
    raw.loc[:40, "a"] -= 30                                   # a heavy tail, as in Bosch
    fit = np.r_[np.ones(200, bool), np.zeros(100, bool)]
    cal = np.arange(200, 300)
    v = raw.to_numpy()
    planted = plant_beyond_range(v[cal[:20]], v.min(0), v.max(0), np.median(v[fit], 0))
    aug = pd.concat([raw, pd.DataFrame(planted, columns=raw.columns)], ignore_index=True)
    y = np.r_[np.zeros(300, int), np.ones(20, int)]
    x = robust_scale_by_group(aug, np.r_[fit, np.zeros(20, bool)], [pd.Series(["g"] * 320)]).to_numpy()
    model = make("robust_z").fit(x[np.r_[fit, np.zeros(20, bool)]])
    idx = np.r_[cal, np.arange(300, 320)]
    s = np.zeros(len(idx)) if constant else model.score(x[idx])
    return auprc(s, y[idx - label_offset])


def test_plant_beyond_range_is_outside_every_real_row():
    rows = np.array([[1.0, -1.0, np.nan]])
    out = plant_beyond_range(rows, lo=np.array([0, -2, 5.0]), hi=np.array([2, 2, 5.0]), center=np.zeros(3))
    assert out.tolist() == [[4.0, -6.0, 6.0]]              # high, low, and a constant column


def test_end_to_end_control_passes_and_fails_for_the_right_reasons():
    assert require(_end_to_end(), "clean") >= 0.9
    with pytest.raises(ControlFailed):                     # labels shifted against rows
        require(_end_to_end(label_offset=20), "misaligned")
    with pytest.raises(ControlFailed):                     # constant scores
        require(_end_to_end(constant=True), "constant")


def test_sensitivity_number_is_low_for_a_constant_scorer():
    x = np.random.default_rng(0).normal(size=(200, 6))
    assert planted_outlier_auprc(lambda z: np.zeros(len(z)), x, np.random.default_rng(1), n_features=3) < 0.2


def test_run_level_metrics_counts():
    scores = np.array([0.1, 0.2, 0.9, 0.8, 0.95])
    y = np.array([0, 0, 0, 1, 1])
    m = run_level_metrics(scores, y, threshold=0.5)
    assert m["recall_at_threshold"] == 1.0
    assert m["fpr_at_threshold"] == pytest.approx(1 / 3)
    assert m["n_test"] == 5 and m["n_test_bad"] == 2 and m["base_rate"] == 0.4
    # control: a threshold above every score catches nothing
    assert run_level_metrics(scores, y, threshold=1.0)["recall_at_threshold"] == 0.0
    # a period with no bad runs: AUPRC and recall are undefined, not 0
    m0 = run_level_metrics(scores[:3], y[:3], threshold=0.5)
    assert np.isnan(m0["auprc"]) and np.isnan(m0["recall_at_threshold"])


def test_ecod_score_does_not_depend_on_the_batch():
    rng = np.random.default_rng(0)
    xtr, xte = rng.normal(size=(300, 4)), rng.normal(size=(50, 4))
    m = make("ecod").fit(xtr)
    alone = np.array([m.score(xte[i : i + 1])[0] for i in range(len(xte))])
    assert np.allclose(alone, m.score(xte))
    assert np.allclose(m.score(xte[:10]), m.score(np.vstack([xte[:10], xte[10:] + 50]))[:10])


def test_ecod_matches_pyod_for_single_rows():
    from pyod.models.ecod import ECOD

    rng = np.random.default_rng(1)
    xtr, xte = rng.normal(size=(200, 3)), rng.normal(size=(5, 3)) * 2
    ref = ECOD().fit(xtr)
    ours = make("ecod").fit(xtr)
    for row in xte:
        assert ours.score(row[None])[0] == pytest.approx(ref.decision_function(row[None])[0], rel=1e-9)


def test_scaling_floor_bounds_a_feature_constant_in_one_group():
    # feature "a" is constant inside group A but varies over all reference rows
    key = pd.Series(["A"] * 6 + ["B"] * 6)
    x = pd.DataFrame({"a": [5.0] * 6 + [0, 2, 4, 6, 8, 10]})
    x.loc[5, "a"] = 5.001                                   # a tiny move in group A
    ref = np.r_[np.ones(5, bool), False, np.ones(6, bool)]
    out = robust_scale_by_group(x, ref, [key])
    assert abs(out["a"].iloc[5]) < 1.0                     # not 0.001 / 1e-6 = 1000
