---
description: Review the current changes against ForgeGuard's safety, testing and research rules
argument-hint: "[path or branch, optional]"
---
Review the changes in $ARGUMENTS (default: `git diff` plus staged changes).

1. Run `pytest -q` and `ruff check src tests experiments scripts dashboard`. Report failures with output.
2. Use the `security-auditor` agent on any change under `src/`, `docker/`, `docker-compose.yml`
   or `configs/tool_manifest.json`.
3. Use the `code-reviewer` agent for correctness.
4. If results JSONs or docs with numbers changed, use the `research-integrity-reviewer` agent.
5. Give one list of findings, most severe first, each with file:line and a concrete failing case.
