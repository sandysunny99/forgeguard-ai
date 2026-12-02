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
