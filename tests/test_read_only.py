"""ForgeGuard itself must never write to the plant (phases 1-2).

Failure control: ``test_scanner_catches_a_planted_write`` proves the scanner finds a write
call when one is present, so a pass on the real package means something.
"""

import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1] / "src" / "forgeguard"
WRITE_CALLS = {
    "write_value", "write_values", "write_attribute", "set_value", "set_attribute",
    "write_register", "write_registers", "write_coil", "write_coils",
    "readwrite_registers", "mask_write_register", "call_method",
}


def write_calls_in(source: str) -> list[str]:
    hits = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr in WRITE_CALLS:
                hits.append(f"line {node.lineno}: .{node.func.attr}()")
    return hits


def test_forgeguard_package_has_no_plant_writes():
    found = {}
    for f in PKG.rglob("*.py"):
        hits = write_calls_in(f.read_text())
        if hits:
            found[str(f.relative_to(PKG))] = hits
    assert not found, f"plant write calls found in forgeguard: {found}"


def test_scanner_catches_a_planted_write():
    planted = "async def f(node):\n    await node.write_value(5.0)\n"
    assert write_calls_in(planted) == ["line 2: .write_value()"]


def lab_imports_in(source: str) -> list[int]:
    lines = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import) and any(a.name.startswith("forgeguard_lab") for a in node.names):
            lines.append(node.lineno)
        if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("forgeguard_lab"):
            lines.append(node.lineno)
    return lines


def test_forgeguard_does_not_import_the_lab_writers():
    found = {str(f): lab_imports_in(f.read_text()) for f in PKG.rglob("*.py")}
    assert not any(found.values()), found
    assert lab_imports_in("from forgeguard_lab.clients import lab_write\n") == [1]  # control
