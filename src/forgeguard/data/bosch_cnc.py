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


BANDS_HZ = [(0, 50), (50, 200), (200, 500), (500, 1000)]


def features_v2(run: Run) -> dict[str, float]:
    """Run features for the baseline: per axis RMS, kurtosis, crest factor and the energy
    share in four frequency bands. Run length is not a feature (it differs between good and
    bad runs for reasons we cannot explain, see docs/DATA_NOTES.md)."""
    out: dict[str, float] = {}
    for i, axis in enumerate("XYZ"):
        s = run.signal[:, i]
        rms = float(np.sqrt(np.mean(s**2)))
        out[f"rms_{axis}"] = rms
        out[f"kurt_{axis}"] = float(((s - s.mean()) ** 4).mean() / (s.var() ** 2 + 1e-12))
        out[f"crest_{axis}"] = float(np.abs(s).max() / (rms + 1e-12))
        spec = np.abs(np.fft.rfft(s)) ** 2
        freqs = np.fft.rfftfreq(len(s), 1 / FS_HZ)
        total = spec.sum() + 1e-12
        for lo, hi in BANDS_HZ:
            out[f"band_{lo}_{hi}_{axis}"] = float(spec[(freqs >= lo) & (freqs < hi)].sum() / total)
    return out


def period_order(period: str) -> tuple[int, int]:
    """'Feb_2019' -> (2019, 2) so periods sort in time."""
    month, year = period.split("_")
    return int(year), 2 if month == "Feb" else 8


def extract_all(root: str | Path):
    """Features for every run under ``root`` (a checkout of boschresearch/CNC_Machining)."""
    import pandas as pd

    rows = []
    for p in sorted(Path(root).rglob("*.h5")):
        run = load_run(p)
        rows.append({"file": str(p.relative_to(root)), "machine": run.machine, "period": run.period,
                     "op": run.op, "label": run.label, "n_samples": len(run.signal), **features_v2(run)})
    return pd.DataFrame(rows)
