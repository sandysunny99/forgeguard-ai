"""Dataset registry: where each dataset comes from, its licence, and file hashes.

Every experiment records the SHA-256 of the files it read, so a result can be tied to
the exact data version (experiment-run rule).
"""

from __future__ import annotations

import hashlib
from pathlib import Path

DATASETS = {
    "hai_21_03": {
        "source": "https://github.com/icsdataset/hai (hai-21.03)",
        "licence": "CC BY-SA 4.0",
        "kind": "attacks only (boiler/turbine HIL), 1 s",
        "fetch": "scripts/fetch_open_data.py hai",
    },
    "bosch_cnc": {
        "source": "https://github.com/boschresearch/CNC_Machining",
        "licence": "data CC BY 4.0, code BSD-3",
        "kind": "CNC vibration, 2 kHz, good/bad runs, 3 machines",
        "fetch": "scripts/fetch_open_data.py bosch --machine M01 --op OP01",
    },
    "polito_rsw": {
        "source": "https://github.com/smartdatapolito/resistance_spot_welding_dataset",
        "licence": "CC BY-NC 4.0 (research use only)",
        "kind": "1,976 spot welds, 79 faulty, voltage/current/force curves",
        "fetch": "scripts/fetch_open_data.py polito",
    },
    "welding_gun": {
        "source": "Zenodo record 7655193 (Wang et al., Sci Data 2024)",
        "licence": "CC BY 4.0",
        "kind": "80 servo-pneumatic guns, car body shop, 1 Hz, setpoints c13-c18",
        "fetch": "manual: download in a browser into data/raw/welding_gun/ (5.3 GB)",
    },
    "faramondi_water": {
        "source": "IEEE DataPort DOI 10.21227/rbvf-2h90",
        "licence": "CC BY 4.0",
        "kind": "attacks + physical faults, same water HIL testbed",
        "fetch": "manual: free IEEE login, then data/raw/faramondi/dataset.zip",
    },
}


def sha256_file(path: str | Path, chunk: int = 1 << 20) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def hash_files(paths: list[str | Path]) -> dict[str, str]:
    return {str(Path(p).name): sha256_file(p) for p in paths}


def fingerprint_tree(root: str | Path, pattern: str = "*.h5") -> str:
    """SHA-256 over the sorted (relative path, file SHA-256) pairs of every matching file.

    Ties a result to the exact files it read, whatever commit or download they came from."""
    root = Path(root)
    h = hashlib.sha256()
    for p in sorted(root.rglob(pattern)):
        h.update(f"{p.relative_to(root).as_posix()}:{sha256_file(p)}\n".encode())
    return h.hexdigest()
