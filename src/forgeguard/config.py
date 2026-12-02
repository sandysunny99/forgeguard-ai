"""Load YAML configs. ``full.yaml`` extends ``light.yaml`` through the ``extends`` key."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "configs"


def _merge(base: dict[str, Any], over: dict[str, Any]) -> dict[str, Any]:
    out = dict(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def load_config(name: str = "light") -> dict[str, Any]:
    path = CONFIG_DIR / (name if name.endswith(".yaml") else f"{name}.yaml")
    cfg = yaml.safe_load(path.read_text())
    parent = cfg.pop("extends", None)
    if parent:
        cfg = _merge(load_config(parent), cfg)
    return cfg


def load_tiers() -> dict[str, Any]:
    return yaml.safe_load((CONFIG_DIR / "tiers.yaml").read_text())


def tier_of(machine: str) -> str:
    return load_tiers()["machines"].get(machine, "R1")
