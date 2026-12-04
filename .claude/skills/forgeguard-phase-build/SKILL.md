---
name: "forgeguard-phase-build"
description: "Use when building the next ForgeGuard-AI task from docs/PHASE_PLAN.md: pick the task, build it with tests, push to GitHub and tick the plan."
---

# ForgeGuard phase build

Repo: https://github.com/sandysunny99/forgeguard-ai (branch `main`). Plan: `docs/PHASE_PLAN.md`.

## Steps

1. **Sync.** Pull `main`. Run `pytest -q` and `ruff check src tests experiments scripts dashboard`. If either fails before you change anything, fix that first and say so.
2. **Pick one task.** Take the first unchecked item of the current phase in `docs/PHASE_PLAN.md`. Skip items marked 🧑 (they need Sandeep) and say which ones are waiting on him. Do not start the next phase before its exit check passes or Sandeep agrees. The guide's sign-off is not needed.
3. **Load the right skill first:**
   - lab, collector, injector or agent tools -> `forgeguard-lab-safety`
   - a new or downloaded dataset -> `forgeguard-dataset-check`
   - any run or reported number -> `forgeguard-experiment-run`
   - any outside skill, plugin, hook, MCP server or package -> `forgeguard-skill-vetting`
4. **Build small.** One task per commit. Keep `src/forgeguard/` read-only (no plant writes, no import of `forgeguard_lab`). New logic gets a test with a failure control. A changed agent tool needs `configs/tool_manifest.json` regenerated in the same commit.
5. **Heavy work goes elsewhere.** Full welding data, 5-seed neural runs or anything over ~10 minutes run in a cloud session or notebook, not on Sandeep's PC. Save results JSONs; never commit raw data, manuals or `.env`.
6. **Check.** Write the failing test first when you can. When something breaks: reproduce it, narrow it to one cause, change one thing at a time. Re-run only failing tests while fixing, then the full suite once. Use the `/review` command (code-reviewer and security-auditor agents) on changes under `src/`, docker files or the manifest.
7. **Verify before you claim done.** Run the check and read its output in this session; "should pass" is not a result. Then **push and tick.** Commit with a clear message, push to `main`, wait for CI, tick the item in `docs/PHASE_PLAN.md` in the same or next commit.
8. **Report.** Tell Sandeep in a few lines: what was built, test and CI result, any numbers (copied from a results JSON field, mean ± 95% CI over 5 seeds), what is next, and anything waiting on him.

## Never

- Weaken or skip `tests/test_read_only.py` or any test to get green.
- Point the injector or lab clients at anything outside the lab network or 127.0.0.1.
- Call the welding-gun data "BMW" data; it is "car body-shop welding-gun data (Wang et al. 2024)".
- Report a number that no results JSON holds.