"""Robust scaling of features per group (machine, process ...) using reference rows only.

Reference rows are training normal rows. Test rows never shape the statistics, so scaling
cannot leak test information. Groups with too few reference rows fall back to a coarser key,
then to all reference rows.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def robust_scale_by_group(
    x: pd.DataFrame,
    ref_mask: np.ndarray,
    keys: list[pd.Series],
    min_ref: int = 5,
    iqr_floor: float = 1e-6,
) -> pd.DataFrame:
    """(x - median) / IQR per group. ``keys`` go from finest to coarsest, e.g.
    [machine+op, machine]; each row uses the finest key with at least ``min_ref`` reference rows."""
    x = x.astype(float)
    ref_mask = np.asarray(ref_mask, dtype=bool)
    out = pd.DataFrame(np.nan, index=x.index, columns=x.columns)
    done = np.zeros(len(x), dtype=bool)

    def stats(rows: pd.DataFrame):
        med = rows.median()
        iqr = (rows.quantile(0.75) - rows.quantile(0.25)).where(lambda s: s > iqr_floor, iqr_floor)
        return med, iqr

    for key in keys:
        key = pd.Series(np.asarray(key), index=x.index)
        for idx in key.groupby(key).groups.values():
            pos = x.index.get_indexer(idx)
            todo = pos[~done[pos]]
            if todo.size == 0:
                continue
            ref = x.iloc[pos[ref_mask[pos]]]
            if len(ref) < min_ref:
                continue
            med, iqr = stats(ref)
            out.iloc[todo] = ((x.iloc[todo] - med) / iqr).to_numpy()
            done[todo] = True
    if not done.all():
        med, iqr = stats(x[ref_mask])
        rest = np.flatnonzero(~done)
        out.iloc[rest] = ((x.iloc[rest] - med) / iqr).to_numpy()
    return out
