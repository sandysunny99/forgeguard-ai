"""Download the open datasets that are reachable from GitHub into data/raw/.

  python scripts/fetch_open_data.py hai                 # HAI 21.03 train1 + test1 (~25 MB)
  python scripts/fetch_open_data.py polito              # spot-welding curves (CC BY-NC)
  python scripts/fetch_open_data.py bosch               # Bosch CNC, pinned git clone (~0.9 GB, 1,702 runs)
  python scripts/fetch_open_data.py bosch --sample --machine M01 --op OP01 --limit 20

Zenodo (welding guns, 5.3 GB) and IEEE DataPort (Faramondi) need a browser download; see
docs/SETUP.md. Each file is saved with its SHA-256 in data/raw/<name>/SHA256SUMS.
"""

from __future__ import annotations

import argparse
import json
import subprocess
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
BOSCH_URL = "https://github.com/boschresearch/CNC_Machining"
BOSCH_COMMIT = "d60581d6a3ab6015dcc5488c3d76112bb8e1bcb1"  # the commit the Phase 1A results used
BOSCH_API = f"https://api.github.com/repos/boschresearch/CNC_Machining/git/trees/{BOSCH_COMMIT}?recursive=1"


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
    ap.add_argument("--sample", action="store_true", help="Bosch: a few files via the GitHub API, not a full clone")
    a = ap.parse_args()

    if a.name == "hai":
        folder = RAW / "hai"
        for u in HAI:
            get(u, folder / f"hai-21.03_{u.rsplit('/', 1)[1]}")
    elif a.name == "polito":
        folder = RAW / "polito"
        for u in POLITO:
            get(u, folder / u.rsplit("/", 1)[1])
    elif not a.sample:
        repo = RAW / "bosch_cnc_repo"
        if not repo.exists():
            subprocess.run(["git", "clone", "--depth", "1", BOSCH_URL, str(repo)], check=True)  # noqa: S603, S607
        git = ["git", "-C", str(repo)]
        subprocess.run([*git, "fetch", "--depth", "1", "origin", BOSCH_COMMIT], check=True)  # noqa: S603, S607
        subprocess.run([*git, "checkout", "--quiet", BOSCH_COMMIT], check=True)  # noqa: S603, S607
        link = RAW / "bosch_cnc"
        if not link.exists():
            try:
                link.symlink_to(repo / "data", target_is_directory=True)
            except OSError:  # Windows without developer mode cannot make symlinks
                print(f"could not link; pass --root {repo / 'data'} to experiments/bosch_baseline.py")
        print(f"done: {link} -> {repo / 'data'} (pinned to commit {BOSCH_COMMIT[:8]})")
        return
    else:
        folder = RAW / "bosch_cnc"
        with urllib.request.urlopen(BOSCH_API, timeout=60) as r:  # noqa: S310
            tree = json.load(r)["tree"]
        want = [t["path"] for t in tree if t["path"].endswith(".h5")
                and f"/{a.machine}/{a.op}/" in f"/{t['path']}"][: a.limit]
        for p in want:
            get(f"{GH}/boschresearch/CNC_Machining/{BOSCH_COMMIT}/{p}", folder / p.split("data/", 1)[-1])
    write_sums(folder)
    print(f"done: {folder}")


if __name__ == "__main__":
    main()
