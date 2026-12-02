"""Measure a tabular dataset before using it (forgeguard-dataset-check skill, step 3).

  python -I scripts/check_dataset.py data/raw/hai/hai-21.03_test1.csv.gz --time time --label attack

Prints shape, dtypes, time step and gaps, label counts and episodes, empty cells, constant
columns and date range, as JSON. It measures; it does not interpret.
"""

from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--time", default=None)
    ap.add_argument("--label", default=None)
    ap.add_argument("--group", default=None, help="column that could leak (machine, gun ...)")
    a = ap.parse_args()

    df = pd.read_csv(a.path)
    df.columns = [c.strip() for c in df.columns]
    out = {
        "path": a.path,
        "shape": list(df.shape),
        "dtypes": df.dtypes.astype(str).value_counts().to_dict(),
        "empty_cells": int(df.isna().sum().sum()),
        "constant_columns": [c for c in df.columns if df[c].nunique(dropna=True) <= 1],
    }
    num = df.select_dtypes("number")
    out["all_zero_rows"] = int((num.fillna(0) == 0).all(axis=1).sum()) if not num.empty else 0
    if a.time:
        t = pd.to_datetime(df[a.time], errors="coerce")
        step = t.diff().dt.total_seconds().dropna()
        nominal = float(step.mode().iloc[0]) if len(step) else float("nan")
        out.update(first=str(t.min()), last=str(t.max()), nominal_step_s=nominal,
                   off_step_count=int((step != nominal).sum()), unparsed_times=int(t.isna().sum()))
    if a.label:
        y = df[a.label]
        out["label_counts"] = {str(k): int(v) for k, v in y.value_counts().items()}
        pos = (y.astype(float) > 0).astype(int).to_numpy()
        d = np.diff(np.concatenate([[0], pos, [0]]))
        lens = (np.flatnonzero(d == -1) - np.flatnonzero(d == 1)).tolist()
        out.update(positive_rate=float(pos.mean()), episodes=len(lens),
                   episode_len_min=min(lens, default=0), episode_len_max=max(lens, default=0))
    if a.group:
        g = df.groupby(a.group)
        out["groups"] = int(g.ngroups)
        if a.label:
            rates = g[a.label].apply(lambda s: float((s.astype(float) > 0).mean()))
            out["group_label_rate_max"] = float(rates.max())
            out["groups_all_positive"] = [str(k) for k, v in rates.items() if v == 1.0]
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
