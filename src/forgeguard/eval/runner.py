"""Write one results JSON per run (experiment-run skill).

Each file records: RQ, config, seed, dataset hashes, metrics, runtime and peak memory.
Report numbers only by copying a named field from these files.
"""

from __future__ import annotations

import json
import math
import platform
import resource
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any


@contextmanager
def timed():
    box: dict[str, float] = {}
    t0 = time.perf_counter()
    try:
        yield box
    finally:
        box["runtime_s"] = time.perf_counter() - t0
        box["peak_rss_mb"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def _clean(obj: Any) -> Any:
    """NaN and infinity become null, so the files are strict JSON."""
    if isinstance(obj, dict):
        return {k: _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):  # numpy scalars
        return _clean(obj.item())
    return obj


def save_result(out_dir: str | Path, name: str, payload: dict[str, Any]) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    payload = {"python": platform.python_version(), "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"), **payload}
    path = out / f"{name}.json"
    path.write_text(json.dumps(_clean(payload), indent=2, allow_nan=False, default=str) + "\n")
    return path
