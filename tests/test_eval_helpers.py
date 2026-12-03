"""Tests for per-group scaling, the planted-outlier control and run-level metrics."""

import numpy as np
import pandas as pd
import pytest

from forgeguard.detect.baselines import make
from forgeguard.detect.scaling import robust_scale_by_group
from forgeguard.eval.controls import ControlFailed, planted_outlier_check
from forgeguard.eval.metrics import run_level_metrics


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


def test_planted_control_passes_with_a_real_detector():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(300, 6))
    model = make("robust_z").fit(x)
    assert planted_outlier_check(model.score, x, np.random.default_rng(1)) >= 0.9


def test_planted_control_handles_negative_tails():
    # 15% of normal rows sit 30 units below the median in one feature (like Bosch period shifts):
    # a fixed +8 shift would leave the planted rows below those tails and the gate would fail
    rng = np.random.default_rng(0)
    x = rng.normal(size=(400, 5))
    x[:60, 0] -= 30
    model = make("robust_z").fit(x)
    assert planted_outlier_check(model.score, x, np.random.default_rng(1)) >= 0.9


def test_planted_control_fails_on_constant_or_misaligned_scores():
    rng = np.random.default_rng(0)
    x = rng.normal(size=(300, 6))
    with pytest.raises(ControlFailed):
        planted_outlier_check(lambda z: np.zeros(len(z)), x, np.random.default_rng(1))
    model = make("robust_z").fit(x)
    with pytest.raises(ControlFailed):  # scores not tied to the rows passed in (index misalignment)
        planted_outlier_check(lambda z: model.score(x[: len(z)]), x, np.random.default_rng(1))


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
