# ForgeGuard-AI

A read-only agentic watchdog that tells **cyber-attacks** from **machine faults** in
automotive plant sensor data, and explains each case with cited evidence. M.Tech CSE thesis
(SRM). This repository covers phases 1 (detect and triage) and 2 (retrieve, investigate, gate).

**Status (4 Dec 2026): phase 1A baselines done; the investigating agent team runs.** The
triage model, Modbus mirror, knowledge index and full evaluation are still to build (see the plan).

## What works now

| Piece | State | Checked by |
|---|---|---|
| Hash-chained audit log, heartbeat, kill switch | Working | `tests/test_audit.py` (edit and delete are detected) |
| Deterministic trust gate | Working | `tests/test_gate_and_tools.py` (uncited, unknown citation, plant action, injected chunk, changed chunk) |
| Read-only tool registry (8 tools), pinned manifest, budget | Working | refuses write tools; refuses a changed manifest |
| Command-vs-physics residuals + rule attribution | Working on simulated data | insider attack vs drift fault; stealthy attack hidden from sensors but seen by the network tap |
| Cost rule with "cannot tell" | Working | `test_cost_rule_bands` |
| Leak-free splits, event metrics, false-alarm budget | Working | a leaking split must raise |
| OPC UA replay server, HMI and attacker clients, passive collector | Working on 127.0.0.1 | `tests/test_lab.py` round trip |
| Investigating team: coordinator, security and maintenance investigators, reporter (`agents/team.py`) | Working with rule investigators (`llm: none`); same nodes wired in LangGraph | `tests/test_agents_team.py`: role tool lists, case-machine and time scope, shared budget, re-plan, kill switch, audit of every call and refusal |
| Local LLM policy (`agents/llm.py`, Ollama on 127.0.0.1 only, no proxy) | Wired and tested with scripted replies; not yet run with a real model | a model that asks for a write tool, another machine, a made-up citation or a plant action is refused or fails the gate |
| Dashboard (`dashboard/app.py`, data layer `ui/data.py`) | Working on the lab cases and simulated demo cases | `tests/test_ui_data.py`, including a headless run of the app |
| `forgeguard watch` (collect, detect, triage, agent team, gate, audit) | Working end to end in a manual lab run | see "Lab run" below |
| No plant writes in `src/forgeguard` | Enforced | `tests/test_read_only.py`, with a planted-write control |

Five of six code mutations tried (gate, cost rule, schedule check, manifest pin, case merge)
made a test fail. The sixth (dropping the audit log's `prev` check) did not, because the
record hash already covers `prev`: that check is redundant, not untested.

## Quick start (light, small PC)

```bash
git clone <this repo> && cd forgeguard-ai
make setup && . .venv/bin/activate
make test                       # 104 tests (lab tests need 127.0.0.1)
make data-hai && make smoke-hai # HAI 21.03 baselines, about 75 s on 2 CPUs
docker compose up --build       # lab: mosquitto, replay, hmi, forgeguard (4 containers)
```

Heavy runs (full welding-gun data, 5.3 GB) go to a free notebook, Codespaces
(`.devcontainer/`) or a cloud session, not your PC. See `docs/SETUP.md`.

## First smoke run (HAI 21.03, not a thesis result)

Fit on the first 80% of train1 (normal), threshold chosen on the last 20% for at most
1 false case per day, scored on test1 (12 h, 5 attacks, attack rate 0.0146). Five seeds.
Numbers copied from `results/hai_baseline/summary.json` (mean ± 95% CI half-width):

| Detector | AUPRC | Attacks caught (of 5) | False cases per day | Shuffled-label control AUPRC |
|---|---|---|---|---|
| Robust z | 0.0100 (seed-independent) | 0 | 0 | 0.0145 ± 0.0005 |
| ECOD | 0.2462 (seed-independent) | 1 | 0 | 0.0147 ± 0.0006 |
| Isolation Forest | 0.1108 ± 0.0425 | 3 | 64.8 ± 28.4 | 0.0148 ± 0.0004 |

What it shows: the pipeline, budget and control work (shuffled labels give the base rate).
The Isolation Forest threshold that met the budget on held-out normal data gave about 65 false
cases per day on the test day, so a budget set on one period does not carry to another. This
matches the problem statement's gap G5. It is one 12-hour test file and one plant, so it is a
pipeline check, not evidence for any RQ. HAI has no faults, so it says nothing about
attack-vs-fault attribution.

## Phase 1A baselines (3 Dec 2026)

Bosch CNC (split by time period) and Polito spot welding (split by car body) baselines,
with dataset checks, are in [`docs/DATA_NOTES.md`](docs/DATA_NOTES.md). Results JSONs are in
`results/*_baseline/`.

## Lab run (manual, 127.0.0.1)

4 Dec 2026: replay server with three guns, 30 s warm-up, then one off-recipe setpoint write of
4.6 on `gun_E01` (insider level). `forgeguard watch` raised one case,
`attack -> security_analyst` (gate passed). The next 30 s window, while the gun was still
settling, **updated the same case** (evidence 2 -> 3) instead of opening a second
`cannot_tell` case as on 2 Dec; the case was closed after the 60 s merge gap. Audit events:
1 `case`, 1 `case_update`, 1 `case_closed`; `forgeguard verify-audit` reports the chain intact.
Same run with the agent team (4 Dec, `llm: none`): the security investigator made 4 read-only
tool calls (write log, device card, ATT&CK T0836, knowledge search), found the 4.6 write off the
approved recipe [4.0, 4.5, 5.0], and the gate passed the report to `security_analyst`; the
audit chain stayed intact. Merging rule: `cases.builder.CaseTracker` (a merged case keeps its highest attack probability,
so a settling window cannot turn an attack into a fault).

## Dashboard (read-only)

```bash
pip install -r requirements/ui.txt
streamlit run dashboard/app.py                  # http://127.0.0.1:8501, reads results/
python scripts/demo_cases.py --out /tmp/fg_demo # 6 SIMULATED cases, one per route, for a look without the lab
FORGEGUARD_RESULTS=/tmp/fg_demo streamlit run dashboard/app.py
```

One row per case; for each case the coordinator's plan, every tool call (and every refused
proposal) of each investigator, the findings with what they cite, the trust gate's route and
reasons, the next checks, and the audit log. It has no buttons that change anything: the kill
switch stays on the command line so each switch is logged with a reason. Usage statistics are
off (`.streamlit/config.toml`); in Docker the dashboard is not on the lab network and is
published only on 127.0.0.1. Demo cases are marked as simulated on screen.

## Paper draft

`paper/` holds the LaTeX draft (IEEE conference). Every result number is a macro in
`paper/numbers.tex`, generated from named fields of `results/*/summary.json` by
`scripts/paper_numbers.py`; `tests/test_paper.py` fails if that file is stale, if the results
section types a decimal by hand, or if a citation is missing from `refs.bib`. Bibliography
entries marked VERIFY still need their titles and authors checked against the source.
`make paper` regenerates the numbers and builds the PDF (needs TeX Live).

## Plan (8 weeks; detailed tasks, dates and exit checks in [`docs/PHASE_PLAN.md`](docs/PHASE_PLAN.md))

| Weeks | Build |
|---|---|
| 1–2 | Welding-gun loader on the full Zenodo files; time-to-fault labels; Modbus mirror in the lab; baselines on welding, CNC, HAI |
| 3–4 | Injector campaigns on real welding streams (3 levels x 4 faults); triage model with Platt calibration; RQ1 and RQ2 runs |
| 5–6 | Knowledge index (manuals, ATT&CK for ICS); vectors + reranker; LangGraph nodes with a local LLM; red-team documents (RQ3) |
| 7–8 | Watchdog hardening, agent vs fixed pipeline (RQ5), full evaluation with 5 seeds, write-up |

## Data

| Dataset | Licence | How to get it |
|---|---|---|
| HAI 21.03 | CC BY-SA 4.0 | `make data-hai` |
| Polito spot welding | CC BY-NC 4.0 (research only) | `python scripts/fetch_open_data.py polito` |
| Bosch CNC | CC BY 4.0 | `python scripts/fetch_open_data.py bosch` |
| Welding guns (Wang et al. 2024) | CC BY 4.0 | Browser download, Zenodo 7655193 |
| Faramondi water HIL | CC BY 4.0 | Browser download, free IEEE login |

Data, manuals and the knowledge index are git-ignored. Never commit them.

## Licence

No licence chosen yet. Note that asyncua is LGPL-3.0 (used unmodified as a library) and any
GPL tools (OpenPLC, GRFICS, Conpot) run as separate, unmodified containers.
