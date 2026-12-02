"""HAI 21.03 loader (attack-only ICS testbed, 1 s).

Measured on test1 (2 Dec 2026): 43,201 rows x 84 columns, 5 attacks, 20 of 79 process
columns never change. Drop constant columns using *training* data only.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

LABEL_COLS = ["attack", "attack_P1", "attack_P2", "attack_P3"]


def load(path: str | Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    df["time"] = pd.to_datetime(df["time"])
    return df


def process_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c != "time" and c not in LABEL_COLS]


def non_constant(train: pd.DataFrame) -> list[str]:
    cols = process_columns(train)
    return [c for c in cols if train[c].nunique(dropna=True) > 1]


def labels(df: pd.DataFrame) -> pd.Series:
    return (df["attack"] > 0).astype(int)
