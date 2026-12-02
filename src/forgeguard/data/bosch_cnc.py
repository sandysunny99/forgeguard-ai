"""Bosch CNC milling vibration loader (.h5, dataset ``vibration_data``, shape (n, 3), 2 kHz).

Measured on 23 files (2 Dec 2026): dtypes mix float32/float64 (cast on load); Z axis has a
gravity offset near -1000 (remove per-run mean); the time period shifts the signal about as
much as the fault does, so split by time period and normalise per machine and process.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import h5py
import numpy as np

FS_HZ = 2000
NAME = re.compile(
    r"(?P<label>good|bad)?_?(?P<machine>M0\d)_(?P<month>[A-Za-z]{3})_(?P<year>\d{4})"
    r"_(?P<op>OP\d\d)_(?P<run>\d{3})"
)


@dataclass
class Run:
    path: Path
    machine: str
    period: str      # e.g. "Aug_2019": use this as the split group
    op: str
    label: str       # "good" | "bad" | "unknown"
    signal: np.ndarray


def parse_name(path: Path, label_from_parent: bool = True) -> dict[str, str]:
    m = NAME.search(path.stem)
    if not m:
        raise ValueError(f"unexpected Bosch file name: {path.name}")
    label = m.group("label") or (path.parent.name if label_from_parent else "unknown")
    if label not in ("good", "bad"):
        label = "unknown"
    return {
        "machine": m.group("machine"),
        "period": f"{m.group('month')}_{m.group('year')}",
        "op": m.group("op"),
        "label": label,
    }


def load_run(path: str | Path) -> Run:
    p = Path(path)
    with h5py.File(p, "r") as f:
        x = np.asarray(f["vibration_data"], dtype=np.float64)
    x = x - x.mean(axis=0, keepdims=True)   # remove gravity offset per run
    meta = parse_name(p)
    return Run(path=p, signal=x, **meta)


def features(run: Run, hf_cut_hz: float = 500.0) -> dict[str, float]:
    """Small, explainable per-run features. Run length is left out on purpose."""
    out: dict[str, float] = {}
    for i, axis in enumerate("XYZ"):
        s = run.signal[:, i]
        out[f"rms_{axis}"] = float(np.sqrt(np.mean(s**2)))
        out[f"kurt_{axis}"] = float(((s - s.mean()) ** 4).mean() / (s.var() ** 2 + 1e-12))
        spec = np.abs(np.fft.rfft(s)) ** 2
        freqs = np.fft.rfftfreq(len(s), 1 / FS_HZ)
        out[f"hf_share_{axis}"] = float(spec[freqs >= hf_cut_hz].sum() / (spec.sum() + 1e-12))
    return out
