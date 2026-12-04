"""Politecnico di Torino resistance spot-welding dataset (CC BY-NC 4.0: research only).

Measured (3 Dec 2026): 1,976 welds, 79 faulty, 28 car bodies, 158 spots. 284 rows have an
all-zero force curve; car body 25 is 100% faulty. Split by car body, never by weld.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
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


ACTIVE_FRAC = 0.02       # a curve is "active" where |x| >= 2% of its peak (ignores a noisy baseline)
RES_CURRENT_FRAC = 0.10  # resistance only where current >= 10% of its peak (no division by ~0)


def _shape(x: np.ndarray, prefix: str) -> dict[str, np.ndarray]:
    """Shape of each row's active part (|x| >= 2% of peak): timing relative to the active length, and
    levels relative to the peak, so a louder weld with the same shape gives the same values."""
    n_rows, n = x.shape
    out = {k: np.full(n_rows, np.nan) for k in
           ("start", "rise", "t_peak", "plateau", "fall", "seg1", "seg2", "seg3", "trend", "rough")}
    for i in range(n_rows):
        peak_all = np.abs(x[i]).max()
        on = np.flatnonzero(np.abs(x[i]) >= ACTIVE_FRAC * peak_all) if peak_all > 0 else np.array([], int)
        if on.size < 6:
            continue
        a = x[i, on[0] : on[-1] + 1]
        peak = np.max(np.abs(a))
        hi = np.flatnonzero(np.abs(a) >= 0.9 * peak)
        thirds = np.array_split(a / peak, 3)
        out["start"][i] = on[0] / n
        out["rise"][i] = hi[0] / len(a)
        out["t_peak"][i] = int(np.argmax(np.abs(a))) / len(a)
        out["plateau"][i] = hi.size / len(a)
        out["fall"][i] = (len(a) - 1 - hi[-1]) / len(a)
        out["seg1"][i], out["seg2"][i], out["seg3"][i] = (t.mean() for t in thirds)
        out["trend"][i] = thirds[2].mean() - thirds[0].mean()
        out["rough"][i] = np.abs(np.diff(a)).mean() / peak
    return {f"{prefix}_{k}": v for k, v in out.items()}


def shape_features(data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Curve-shape features per weld (plan task 1A.7), aligned with ``curve_features`` rows.

    Per curve: active start, rise time to 90% of peak, time to peak, plateau fraction (>= 90% of
    peak), fall time, mean of each third relative to the peak, end-minus-start trend, roughness.
    Dynamic resistance R = voltage / current where current >= 10% of its peak: mean, time of its peak, and
    drop from peak to end relative to the peak (a common weld-quality signal). All-zero force
    curves give NaN force features, as in ``curve_features``.
    """
    curves = {}
    for name, prefix in (("current", "Current T-"), ("voltage", "Voltage T-"), ("force", "Force T-")):
        df = data[name]
        curves[name] = np.nan_to_num(df[[c for c in df.columns if c.startswith(prefix)]].to_numpy(float))
    cols: dict[str, np.ndarray] = {}
    for name, x in curves.items():
        cols.update(_shape(x, f"shape_{name}"))
    i_c, v_c = curves["current"], curves["voltage"]
    r_mean, r_tpk, r_drop = (np.full(len(i_c), np.nan) for _ in range(3))
    for k in range(len(i_c)):
        peak_i = np.abs(i_c[k]).max()
        on = np.flatnonzero(np.abs(i_c[k]) >= RES_CURRENT_FRAC * peak_i) if peak_i > 0 else np.array([], int)
        if on.size < 6:
            continue
        r = v_c[k, on] / i_c[k, on]
        r_mean[k] = r.mean()
        r_tpk[k] = int(np.argmax(r)) / len(r)
        r_drop[k] = (r.max() - r[-max(1, len(r) // 10):].mean()) / max(abs(r.max()), 1e-12)
    cols.update({"res_mean": r_mean, "res_t_peak": r_tpk, "res_drop": r_drop})
    out = pd.DataFrame(cols, index=data["labels"].index)
    zero = zero_force_rows(data["force"]).to_numpy()
    out.loc[zero, [c for c in out.columns if c.startswith("shape_force_")]] = np.nan
    return out
