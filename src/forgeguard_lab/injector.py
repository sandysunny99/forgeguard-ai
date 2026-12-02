"""Attack and fault injection with exact labels.

Offline functions work on (setpoint, measured) arrays from real data (welding guns) or the
simulator, so every experiment knows the ground truth. The plant's reaction to an injected
setpoint uses the first-order lag model fitted on normal data.

Attacker levels (problem statement O1):

* ``naive``    - setpoint jumps outside its normal range; the plant follows; no hiding.
* ``insider``  - setpoint changes inside its normal range at an off-schedule time.
* ``stealthy`` - slow setpoint ramp; the *reported* setpoint is spoofed to look unchanged,
                 so in sensor data it looks like a drift fault. Only the network write log
                 shows it. This is the case the "cannot tell" route exists for.

Faults: ``drift`` (slow offset), ``stuck`` (value freezes), ``noise`` (variance grows),
``sluggish`` (plant responds slower, e.g. leaking seal or worn valve).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from forgeguard.detect.residuals import LagModel

ATTACK_LEVELS = ("naive", "insider", "stealthy")
FAULT_KINDS = ("drift", "stuck", "noise", "sluggish")


@dataclass
class Injected:
    setpoint_reported: np.ndarray
    measured_reported: np.ndarray
    label: np.ndarray                    # 0 normal, 1 attack, 2 fault
    network_writes: list[dict] = field(default_factory=list)   # what a passive tap would see
    meta: dict = field(default_factory=dict)


def _propagate(model: LagModel, delta_s: np.ndarray) -> np.ndarray:
    """Plant response to a setpoint change: dm[t+1] = a*dm[t] + b*ds[t]."""
    dm = np.zeros_like(delta_s)
    for t in range(len(delta_s) - 1):
        dm[t + 1] = model.a * dm[t] + model.b * delta_s[t]
    return dm


def inject_attack(setpoint, measured, model: LagModel, level: str, start: int, duration: int,
                  rng: np.random.Generator) -> Injected:
    if level not in ATTACK_LEVELS:
        raise ValueError(level)
    s, m = np.asarray(setpoint, float).copy(), np.asarray(measured, float).copy()
    n = len(s)
    end = min(start + duration, n)
    span = np.nanpercentile(s, 99) - np.nanpercentile(s, 1) or (abs(np.nanmean(s)) * 0.1 + 1.0)
    delta = np.zeros(n)
    if level == "naive":
        delta[start:end] = 0.6 * span * rng.choice([-1, 1])
    elif level == "insider":
        delta[start:end] = 0.15 * span * rng.choice([-1, 1])
    else:  # stealthy ramp
        delta[start:end] = np.linspace(0, 0.25 * span, end - start) * rng.choice([-1, 1])
    m_true = m + _propagate(model, delta)
    s_true = s + delta
    label = np.zeros(n, dtype=int)
    label[start:end] = 1
    writes = [{"t_idx": int(start), "node": "setpoint", "value": float(s_true[start])}]
    if level == "stealthy":
        writes += [{"t_idx": int(t), "node": "setpoint", "value": float(s_true[t])}
                   for t in range(start + 30, end, 30)]
        s_rep = s                      # reported setpoint spoofed to the old value
    else:
        s_rep = s_true
    return Injected(s_rep, m_true, label, writes, {"kind": "attack", "level": level,
                                                    "start": start, "end": end})


def inject_fault(setpoint, measured, model: LagModel, kind: str, start: int, duration: int,
                 rng: np.random.Generator) -> Injected:
    if kind not in FAULT_KINDS:
        raise ValueError(kind)
    s, m = np.asarray(setpoint, float).copy(), np.asarray(measured, float).copy()
    n = len(s)
    end = min(start + duration, n)
    scale = np.nanstd(m) or 1.0
    if kind == "drift":
        m[start:end] += np.linspace(0, 1.5 * scale, end - start) * rng.choice([-1, 1])
    elif kind == "stuck":
        m[start:end] = m[start]
    elif kind == "noise":
        m[start:end] += rng.normal(0, 1.0 * scale, end - start)
    else:  # sluggish: same setpoint, slower response
        slow = LagModel(a=min(0.5 + model.a / 2, 0.995), b=0, c=0)
        k = (1 - slow.a)
        for t in range(max(start, 1), end):
            m[t] = slow.a * m[t - 1] + k * (model.gain * s[t - 1] if np.isfinite(model.gain) else s[t - 1])
    label = np.zeros(n, dtype=int)
    label[start:end] = 2
    return Injected(s, m, label, [], {"kind": "fault", "fault": kind, "start": start, "end": end})


def simulate_machine(n: int, tau_s: float = 8.0, noise: float = 0.02, recipe_every: int = 600,
                     levels=(4.0, 4.5, 5.0), rng: np.random.Generator | None = None):
    """A simple servo axis: setpoint follows a recipe schedule, measured lags behind.

    Returns (t_s, setpoint, measured, recipe_change_idx). Used for tests and when no real
    data is mounted in the lab.
    """
    rng = rng or np.random.default_rng(0)
    t = np.arange(n, dtype=float)
    s = np.empty(n)
    changes = []
    cur = levels[0]
    for i in range(n):
        if i % recipe_every == 0 and i:
            cur = float(rng.choice(levels))
            changes.append(i)
        s[i] = cur
    a = np.exp(-1 / tau_s)
    m = np.empty(n)
    m[0] = s[0]
    for i in range(1, n):
        m[i] = a * m[i - 1] + (1 - a) * s[i - 1] + rng.normal(0, noise)
    return t, s, m, changes
