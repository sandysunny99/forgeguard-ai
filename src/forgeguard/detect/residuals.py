"""Command-vs-physics check (RQ1).

Idea: in normal operation the measured value follows its setpoint with a lag. Fit a small
first-order model on normal data:

    m[t+1] = a * m[t] + b * s[t] + c

Then the one-step residual says how far the plant is from what the command predicts.
The attribution features combine the residual with *when the command last changed*:

* a large residual soon after a setpoint write is **command-led** (attack-like: someone
  changed the command, as in the 2026 refrigeration attacks where the setpoint moved first
  and the temperature lagged);
* a large residual with no recent write is **physics-led** (fault-like: wear, leak, drift);
* a measured value that tracks a *changed* setpoint perfectly while a related sensor
  disagrees is a spoofing hint (left for the agents to check).

This module is detection logic only. It never writes to the plant.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class LagModel:
    a: float = 1.0
    b: float = 0.0
    c: float = 0.0
    resid_std: float = 1.0
    run_std: float = 1.0          # spread of the free-run residual on normal data
    reset_every: int = 300        # free-run window (samples) before re-anchoring

    @classmethod
    def fit(cls, setpoint: np.ndarray, measured: np.ndarray, std_floor: float = 1e-6,
            reset_every: int = 300) -> LagModel:
        s, m = np.asarray(setpoint, float), np.asarray(measured, float)
        ok = np.isfinite(s[:-1]) & np.isfinite(m[:-1]) & np.isfinite(m[1:])
        X = np.column_stack([m[:-1][ok], s[:-1][ok], np.ones(ok.sum())])
        y = m[1:][ok]
        if np.ptp(s[:-1][ok]) < 1e-9:
            # Setpoint never moved in the fit window: gain cannot be identified, so assume
            # unit gain (m -> s) and fit only the lag: (m[t+1]-s) = a (m[t]-s).
            d0, d1 = m[:-1][ok] - s[:-1][ok], m[1:][ok] - s[:-1][ok]
            a = float(np.clip(d0 @ d1 / max(d0 @ d0, 1e-12), 0.0, 0.999))
            coef = np.array([a, 1.0 - a, 0.0])
        else:
            coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        r = y - X @ coef
        model = cls(a=float(coef[0]), b=float(coef[1]), c=float(coef[2]),
                    resid_std=float(max(np.std(r), std_floor)), reset_every=reset_every)
        run = model.free_run_residual(s, m)
        model.run_std = float(max(np.nanstd(run), std_floor))
        return model

    def free_run_residual(self, setpoint: np.ndarray, measured: np.ndarray) -> np.ndarray:
        """Measured minus the model driven by the setpoint alone, re-anchored to the measured
        value every ``reset_every`` samples. Catches slow drifts that a one-step residual misses."""
        s, m = np.asarray(setpoint, float), np.asarray(measured, float)
        sim = np.empty_like(m)
        for t in range(len(m)):
            if t % self.reset_every == 0 or not np.isfinite(sim[t - 1]):
                sim[t] = m[t]
            else:
                sim[t] = self.a * sim[t - 1] + self.b * s[t - 1] + self.c
        return m - sim

    def residual_z(self, setpoint: np.ndarray, measured: np.ndarray) -> np.ndarray:
        s, m = np.asarray(setpoint, float), np.asarray(measured, float)
        pred = self.a * m[:-1] + self.b * s[:-1] + self.c
        z = np.empty_like(m)
        z[0] = 0.0
        z[1:] = (m[1:] - pred) / self.resid_std
        return z

    @property
    def gain(self) -> float:
        """Steady-state gain m/s; close to 1 when the plant follows its setpoint."""
        return self.b / (1 - self.a) if abs(1 - self.a) > 1e-9 else float("nan")


def command_events(setpoint: np.ndarray, min_step: float) -> np.ndarray:
    """Boolean array: True where the setpoint changed by at least ``min_step``."""
    s = np.asarray(setpoint, float)
    ev = np.zeros_like(s, dtype=bool)
    ev[1:] = np.abs(np.diff(s)) >= min_step
    return ev


def seconds_since_last(events: np.ndarray, t_s: np.ndarray) -> np.ndarray:
    out = np.full(len(events), np.inf)
    last = None
    for i, e in enumerate(events):
        if e:
            last = t_s[i]
        if last is not None:
            out[i] = t_s[i] - last
    return out


def attribution_features(
    model: LagModel,
    setpoint: np.ndarray,
    measured: np.ndarray,
    t_s: np.ndarray,
    min_step: float,
    command_window_s: float = 120.0,
    smooth: int = 5,
    approved_idx: list[int] | None = None,
    approved_tol: int = 5,
    normal_range: tuple[float, float] | None = None,
) -> pd.DataFrame:
    """Per-sample features for attribution.

    * ``resid_abs_z``     - physics disagrees with the reported command (fault or spoofing):
      the larger of the one-step and free-run residuals
    * ``cmd_recent``      - any setpoint change in the last ``command_window_s``
    * ``unsched_recent``  - a setpoint change that is not on the approved recipe schedule
    * ``sp_out_of_range`` - setpoint outside the range seen in normal training data
    """
    z = model.residual_z(setpoint, measured)
    absz = pd.Series(np.abs(z)).rolling(smooth, min_periods=1).mean().to_numpy()
    runz = np.abs(model.free_run_residual(setpoint, measured)) / model.run_std
    s = np.asarray(setpoint, float)
    ev = command_events(s, min_step)
    approved = np.zeros_like(ev)
    for i in approved_idx or []:
        approved[max(i - approved_tol, 0) : i + approved_tol + 1] = True
    unsched = ev & ~approved
    lo, hi = normal_range if normal_range else (np.nanmin(s), np.nanmax(s))
    return pd.DataFrame({
        "resid_abs_z": np.maximum(absz, runz),
        "step_z": absz,
        "run_z": runz,
        "cmd_recent": (seconds_since_last(ev, t_s) <= command_window_s).astype(int),
        "unsched_recent": (seconds_since_last(unsched, t_s) <= command_window_s).astype(int),
        "sp_out_of_range": ((s < lo) | (s > hi)).astype(int),
    })


def rule_attribution(features: pd.DataFrame, z_alarm: float = 4.0) -> np.ndarray:
    """Transparent RQ1 baseline rule: 'attack' / 'fault' / 'normal'.

    * an off-schedule or out-of-range command            -> attack (the command moved first)
    * physics off its command with no command change     -> fault
    Spoofed setpoints (stealthy level) land in 'fault' here; ``unreported_writes`` with the
    network log is what turns them into 'attack' or 'cannot tell'.
    """
    alarm = features["resid_abs_z"].to_numpy() >= z_alarm
    cmd = features["cmd_recent"].to_numpy() == 1
    bad_cmd = (features["unsched_recent"].to_numpy() == 1) | (features["sp_out_of_range"].to_numpy() == 1)
    out = np.full(len(features), "normal", dtype=object)
    out[alarm & ~cmd] = "fault"
    out[bad_cmd] = "attack"
    return out


def unreported_writes(network_write_idx: list[int], reported_setpoint: np.ndarray,
                      min_step: float, tol: int = 5) -> list[int]:
    """Writes seen by the passive network tap with no matching change in the reported
    setpoint: a sign the reported value is spoofed (ATT&CK for ICS T0856)."""
    ev = np.flatnonzero(command_events(reported_setpoint, min_step))
    return [i for i in network_write_idx if not np.any(np.abs(ev - i) <= tol)]
