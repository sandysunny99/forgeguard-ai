"""The paper's numbers must come from the results JSONs, and its citations must exist.

Failure controls: a changed JSON value must change numbers.tex; a typed decimal and an
undefined macro planted in results text must be caught.
"""

import importlib.util
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper"
spec = importlib.util.spec_from_file_location("paper_numbers", ROOT / "scripts" / "paper_numbers.py")
pn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pn)

DECIMAL = re.compile(r"(?<![\w\\])\d+\.\d+")
MACRO = re.compile(r"\\((?:Bosch|Polito|Hai|Drift|Sup)[A-Za-z]*)")


def _strip_comments(tex: str) -> str:
    return "\n".join(re.sub(r"(?<!\\)%.*", "", line) for line in tex.splitlines())


NOT_RESULTS = re.compile(r"\d+\.\d+\.\d+\.\d+|HAI 21\.03")    # an IP address, the dataset's release name


def typed_decimals(tex: str) -> list[str]:
    return DECIMAL.findall(NOT_RESULTS.sub("", _strip_comments(tex)))


def undefined_macros(tex: str, numbers: str) -> set[str]:
    defined = set(re.findall(r"\\newcommand\{\\(\w+)\}", numbers))
    return set(MACRO.findall(_strip_comments(tex))) - defined


def test_numbers_tex_matches_results_jsons():
    assert (PAPER / "numbers.tex").read_text() == pn.build(ROOT / "results"), \
        "run: python scripts/paper_numbers.py"


def test_changed_result_changes_numbers(tmp_path):
    shutil.copytree(ROOT / "results", tmp_path / "results", ignore=shutil.ignore_patterns("audit", "*.jsonl"))
    f = tmp_path / "results" / "bosch_baseline" / "summary.json"
    d = json.loads(f.read_text())
    d["summary"]["robust_z"]["auprc"]["mean"] += 0.1
    f.write_text(json.dumps(d))
    assert pn.build(tmp_path / "results") != (PAPER / "numbers.tex").read_text()


def test_results_section_has_no_typed_decimals_and_no_undefined_macros():
    tex = (PAPER / "sections" / "results.tex").read_text()
    numbers = (PAPER / "numbers.tex").read_text()
    assert typed_decimals(tex) == []
    assert undefined_macros(tex, numbers) == set()
    # controls
    assert typed_decimals("AUPRC 0.183 here % but 0.5 in a comment is fine") == ["0.183"]
    assert typed_decimals("HAI 21.03 on 127.0.0.1 gave 0.25") == ["0.25"]
    assert undefined_macros(r"\BoschRzAuprcTypo", numbers) == {"BoschRzAuprcTypo"}


def test_every_citation_is_in_the_bibliography():
    keys = set(re.findall(r"@\w+\{([^,]+),", (PAPER / "refs.bib").read_text()))
    cited = set()
    for f in [PAPER / "main.tex", *(PAPER / "sections").glob("*.tex")]:
        for group in re.findall(r"\\cite\{([^}]+)\}", f.read_text()):
            cited |= {k.strip() for k in group.split(",")}
    assert cited and cited <= keys, cited - keys


def test_welding_data_is_never_called_bmw():
    for f in PAPER.rglob("*"):
        if f.is_file() and f.suffix in (".tex", ".bib"):
            assert "BMW" not in f.read_text(), f
