---
paths:
  - "**/*.py"
---
# Code style

- Python 3.11+, `from __future__ import annotations`, type hints on public functions.
- ruff with line length 120 (`make lint`). No new dependency without an exact pin in
  `requirements/*.txt` and its licence in the comment.
- Small modules with a docstring that says what the module does and what it never does.
- Detectors expose `fit(x)` and `score(x)` (higher = more anomalous). Fit on normal training data only.
- No hard-coded paths: read them from `configs/*.yaml` through `forgeguard.config.load_config`.
- Never use `assert` as a runtime check in `src/` (it is stripped by `python -O`); raise an exception.
