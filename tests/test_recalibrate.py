"""Per-period recalibration: first-runs selection, per-group thresholds, no scored run reused."""

import numpy as np
import pandas as pd
import pytest

from forgeguard.detect.recalibrate import check_disjoint, recal_split, thresholds_per_group


def test_recal_split_takes_the_first_runs_of_each_group_by_order():
    groups = pd.Series(["A"] * 10 + ["B"] * 4)
    order = pd.Series([f"f{i:02d}" for i in (9, 8, 7, 6, 5, 4, 3, 2, 1, 0)] + ["b3", "b2", "b1", "b0"])
    mask = recal_split(groups, order, frac=0.2, min_n=3)
    # group A: 10 rows, max(3, ceil(2)) = 3 earliest files f00, f01, f02 = the last 3 rows
    assert mask[:10].tolist() == [False] * 7 + [True] * 3
    # group B: 4 rows -> 3 earliest (b0, b1, b2)
    assert mask[10:].tolist() == [False, True, True, True]


def test_small_group_is_all_recalibration():
    mask = recal_split(pd.Series(["A"] * 4), pd.Series(range(4)), frac=0.2, min_n=5)
    assert mask.all()


def test_thresholds_per_group_and_fallback():
    scores = np.array([1, 2, 3, 4, 5, 100, 10, 20, 30, 40, 50, 1000, 7.0])
    groups = np.array(["A"] * 6 + ["B"] * 6 + ["C"])
    recal = np.array([1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 0, 1], bool)
    th = thresholds_per_group(scores, groups, recal, quantile=0.5, fallback=-1.0, min_n=5)
    assert th[5] == 3.0 and th[11] == 30.0          # median of each group's recalibration scores
    assert th[12] == -1.0                            # group C has 1 recalibration row: fallback
    # control: the unscored outliers (100, 1000) did not move their group's threshold
    assert th[0] == th[5] and th[6] == th[11]


def test_check_disjoint_raises_on_reuse():
    check_disjoint(np.array([1, 0, 0], bool), np.array([0, 1, 1], bool))
    with pytest.raises(ValueError):
        check_disjoint(np.array([1, 1, 0], bool), np.array([0, 1, 1], bool))
