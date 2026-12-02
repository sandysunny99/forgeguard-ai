"""Download the open datasets that are reachable from GitHub into data/raw/.

  python scripts/fetch_open_data.py hai                 # HAI 21.03 train1 + test1 (~25 MB)
  python scripts/fetch_open_data.py polito              # spot-welding curves (CC BY-NC)
  python scripts/fetch_open_data.py bosch --machine M01 --op OP01 --limit 20

Zenodo (welding guns, 5.3 GB) and IEEE DataPort (Faramondi) need a browser download; see
docs/SETUP.md. Each file is saved with its SHA-256 in data/raw/<name>/SHA256SUMS.
"""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from forgeguard.data.registry import sha256_file  # noqa: E402

RAW = Path(__file__).resolve().parents[1] / "data" / "raw"
GH = "https://raw.githubusercontent.com"
HAI = [f"{GH}/icsdataset/hai/master/hai-21.03/{f}" for f in ("train1.csv.gz", "test1.csv.gz")]
POLITO = [f"{GH}/smartdatapolito/resistance_spot_welding_dataset/main/{f}.csv"
          for f in ("labels", "current", "voltage", "force")]
BOSCH_API = "https://api.github.com/repos/boschresearch/CNC_Machining/git/trees/main?recursive=1"


def get(url: str, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        print(f"have {dest.name}")
        return dest
    print(f"get  {url}")
    with urllib.request.urlopen(url, timeout=120) as r, open(dest, "wb") as f:  # noqa: S310
        f.write(r.read())
    return dest


def write_sums(folder: Path) -> None:
    lines = [f"{sha256_file(p)}  {p.name}" for p in sorted(folder.glob("*")) if p.is_file()
             and p.name != "SHA256SUMS"]
    (folder / "SHA256SUMS").write_text("\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=["hai", "polito", "bosch"])
    ap.add_argument("--machine", default="M01")
    ap.add_argument("--op", default="OP01")
    ap.add_argument("--limit", type=int, default=20)
    a = ap.parse_args()

    if a.name == "hai":
        folder = RAW / "hai"
        for u in HAI:
            get(u, folder / f"hai-21.03_{u.rsplit('/', 1)[1]}")
    elif a.name == "polito":
        folder = RAW / "polito"
        for u in POLITO:
            get(u, folder / u.rsplit("/", 1)[1])
    else:
        folder = RAW / "bosch_cnc"
        with urllib.request.urlopen(BOSCH_API, timeout=60) as r:  # noqa: S310
            tree = json.load(r)["tree"]
        want = [t["path"] for t in tree if t["path"].endswith(".h5")
                and f"/{a.machine}/{a.op}/" in f"/{t['path']}"][: a.limit]
        for p in want:
            get(f"{GH}/boschresearch/CNC_Machining/main/{p}", folder / p.split("data/", 1)[-1])
    write_sums(folder)
    print(f"done: {folder}")


if __name__ == "__main__":
    main()
