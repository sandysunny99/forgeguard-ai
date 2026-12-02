"""Car body-shop welding-gun loader (Wang et al., Sci Data 2024; Zenodo 7655193).

Do not call this "BMW" data: the paper says only "a leading car manufacturer".

Columns (Zenodo record text): c1 electrode cap offset, c2 electrode force, c3 electrode
position, c4 force build-up, c5 balance pressure, c6 friction, c7 maximum aperture,
c8 maximum electrode force, c9 "Mtart friction" (as printed), c10 US2 (holds text "off"),
c11 welding point count, c12 position count, c13-c18 setpoints (counterbalance pressure,
electrode force, electrode position, sheet thickness, velocity, force build-up),
c19 "offset value in robot" (holds large integers: check before use).

The ``error`` column holds the series' final fault code on every row; the fault onset is
not given. We build time-to-fault labels ourselves.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd

# (setpoint column, measured column, name) pairs for the command-vs-physics check (RQ1)
SETPOINT_PAIRS = [
    ("c13", "c5", "balance_pressure"),
    ("c14", "c2", "electrode_force"),
    ("c15", "c3", "electrode_position"),
    ("c18", "c4", "force_build_up"),
]
FAULT_CODES = {
    "E000": "normal",
    "E001": "counterbalance timeout",
    "E002": "electrode broke",
    "E003": "unwanted movement",
    "E004": "drift",
}


def normalise_code(code: str) -> str:
    """'E03', 'E003' and 'e3' all become 'E003'."""
    m = re.fullmatch(r"[Ee]0*(\d+)", str(code).strip())
    return f"E{int(m.group(1)):03d}" if m else str(code)


def load(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["time"] = pd.to_datetime(df["time"])
    df["error"] = df["error"].map(normalise_code)
    num = [f"c{i}" for i in range(1, 20) if f"c{i}" != "c10"]
    df[num] = df[num].apply(pd.to_numeric, errors="coerce")
    return df


def clean(df: pd.DataFrame, max_missing: float = 0.40) -> pd.DataFrame | None:
    """Cleaning rules from the paper. Returns None when the gun should be dropped.

    Keep the raw file too: the authors kept gaps and outliers on purpose.
    """
    out = df.set_index("time").sort_index()
    out = out[~out.index.duplicated()]
    num = [c for c in out.columns if c.startswith("c") and c != "c10"]
    if out[num].isna().mean().mean() > max_missing:
        return None
    out = out[num + ["error"]].resample("1s").first()
    out["non_welding"] = out["c16"] > 6          # sheet thickness > 6: cap dressing/change
    out[num] = out[num].ffill()
    out["error"] = out["error"].ffill()
    return out


def add_time_to_fault(df: pd.DataFrame, pre_fault_hours: float = 6.0) -> pd.DataFrame:
    """Each series ends in its fault. Label the last N hours as 'pre_fault'."""
    out = df.copy()
    end = out.index.max()
    out["time_to_fault_s"] = (end - out.index).total_seconds()
    out["pre_fault"] = (out["time_to_fault_s"] <= pre_fault_hours * 3600).astype(int)
    return out


def setpoint_residuals(df: pd.DataFrame) -> pd.DataFrame:
    """Measured minus setpoint for each pair (raw residual; the lag model is in detect)."""
    return pd.DataFrame(
        {name: df[m] - df[s] for s, m, name in SETPOINT_PAIRS}, index=df.index
    ).replace([np.inf, -np.inf], np.nan)
