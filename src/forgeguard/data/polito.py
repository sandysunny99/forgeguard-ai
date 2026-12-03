"""Politecnico di Torino resistance spot-welding dataset (CC BY-NC 4.0: research only).

Measured (3 Dec 2026): 1,976 welds, 79 faulty, 28 car bodies, 158 spots. 284 rows have an
all-zero force curve; car body 25 is 100% faulty. Split by car body, never by weld.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd


def load(folder: str | Path) -> dict[str, pd.DataFrame]:
    f = Path(folder)
    return {name: pd.read_csv(f / f"{name}.csv") for name in ("labels", "current", "voltage", "force")}


def zero_force_rows(force: pd.DataFrame) -> pd.Series:
    curve = force[[c for c in force.columns if c.startswith("Force T-")]]
    return (curve.fillna(0) == 0).all(axis=1)


def curve_features(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Per-weld features from the three 1000-sample curves.

    All-zero force curves (284 welds) are treated as missing force, not as zero force:
    their force features are NaN and ``force_missing`` is 1.
    """
    import numpy as np

    out = data["labels"][["Car Body", "Welding Spot", "Date", "Fault"]].copy()
    for name, prefix in (("current", "Current T-"), ("voltage", "Voltage T-"), ("force", "Force T-")):
        df = data[name]
        x = df[[c for c in df.columns if c.startswith(prefix)]].to_numpy(float)
        x = np.nan_to_num(x)
        on = np.abs(x) > 1e-9
        out[f"{name}_mean"] = x.mean(axis=1)
        out[f"{name}_max"] = x.max(axis=1)
        out[f"{name}_std"] = x.std(axis=1)
        out[f"{name}_energy"] = (x**2).sum(axis=1)
        out[f"{name}_active"] = on.sum(axis=1)
        out[f"{name}_slope"] = np.polyfit(np.arange(x.shape[1]), x.T, 1)[0]
    zero = zero_force_rows(data["force"]).to_numpy()
    out["force_missing"] = zero.astype(int)
    out.loc[zero, [c for c in out.columns if c.startswith("force_") and c != "force_missing"]] = np.nan
    return out
