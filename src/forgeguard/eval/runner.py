"""Write one results JSON per run (experiment-run skill).

Each file records: RQ, config, seed, dataset hashes, metrics, runtime and peak memory.
Report numbers only by copying a named field from these files.
"""

from __future__ import annotations

import json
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


def save_result(out_dir: str | Path, name: str, payload: dict[str, Any]) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    payload = {"python": platform.python_version(), "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"), **payload}
    path = out / f"{name}.json"
    path.write_text(json.dumps(payload, indent=2, default=float) + "\n")
    return path
