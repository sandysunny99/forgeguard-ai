"""ForgeGuard-AI: a read-only watchdog that tells cyber-attacks from machine faults.

Rule for this package (phases 1-2): nothing under ``forgeguard`` may write to a PLC,
OPC UA node or Modbus register. ``tests/test_read_only.py`` scans the source and fails
if a write call appears. Only ``forgeguard_lab`` (the isolated replay lab) writes.
"""

__version__ = "0.1.0"
