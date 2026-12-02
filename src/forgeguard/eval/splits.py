"""Leak-free splits: by machine / gun / car body, or by time period. Never random rows."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

import numpy as np


def group_split(groups: Sequence, test_groups: Sequence) -> tuple[np.ndarray, np.ndarray]:
    g = np.asarray(groups)
    test = np.isin(g, np.asarray(test_groups))
    return np.flatnonzero(~test), np.flatnonzero(test)


def group_kfold(groups: Sequence, k: int = 5, seed: int = 0) -> Iterator[tuple[np.ndarray, np.ndarray]]:
    g = np.asarray(groups)
    uniq = np.unique(g)
    rng = np.random.default_rng(seed)
    rng.shuffle(uniq)
    for fold in np.array_split(uniq, k):
        yield group_split(g, fold)


def time_period_split(periods: Sequence, train_periods: Sequence) -> tuple[np.ndarray, np.ndarray]:
    """Train on named periods, test on the rest (Bosch CNC: train 2019, test 2020-2021)."""
    p = np.asarray(periods)
    train = np.isin(p, np.asarray(train_periods))
    return np.flatnonzero(train), np.flatnonzero(~train)


def assert_no_leak(groups: Sequence, train_idx: np.ndarray, test_idx: np.ndarray) -> None:
    g = np.asarray(groups)
    shared = set(g[train_idx]) & set(g[test_idx])
    if shared:
        raise ValueError(f"split leaks groups into both train and test: {sorted(shared)[:5]}")
