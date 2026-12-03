# Phase-wise build plan

The working plan for building ForgeGuard-AI from 3 December 2026. Pick the next unchecked
task, build it on a small commit with tests, push, and tick it here. Each phase ends with an
exit check; do not start the next phase until it passes or the guide agrees to move on.

Legend: ✅ done · ⬜ to do · 🧑 needs Sandeep (browser, college access, guide)

Useful in Claude Code: `/run-experiment`, `/check-dataset`, `/lab-demo`, `/review`, and the
skills in `.claude/skills/`. Heavy runs (full welding data, 5 seeds of a neural model) go to
Kaggle/Colab/Codespaces or a cloud session, not the PC.

## Phase 0: gather (finish in the first days)

- ✅ Repo skeleton, pinned stacks, lab, tests, CI, Claude Code layout (2 Dec)
- ✅ HAI 21.03 smoke run at the fixed false-alarm budget (2 Dec)
- 🧑 Send the problem statement to Dr. Jothi Kumar; agree title, RQs and parameters (tiers, cost ratio, budget)
- 🧑 Download the welding-gun data (Zenodo 7655193) and Faramondi (free IEEE login); see `docs/SETUP.md`
- 🧑 Download the manuals (ABB GWT C9, one pneumatic cylinder manual, Haas mill, SKF bearing guide) into `manuals/`
- 🧑 Tell Claude the PC's RAM and GPU (fixes the local LLM choice); write them in `CLAUDE.local.md`
- 🧑 Novelty search in IEEE Xplore / Scopus with college access; save the search log
- ⬜ Fetch ATT&CK for ICS (STIX JSON from GitHub) and check it with `/check-dataset`

## Phase 1A: data and baselines (weeks 1–2)

Day 1 (3 Dec), in order, each one a commit:

1. ✅ `scripts/fetch_open_data.py polito` + `bosch`; run `/check-dataset` on both; write `docs/DATA_NOTES.md` (3 Dec)
2. ✅ Bosch CNC baseline: features per run, split by time period (train 2019, test 2020–2021),
   per machine/process normalisation; results JSON with 5 seeds (`experiments/bosch_baseline.py`) (3 Dec)
3. ✅ Polito baseline: split by car body; flag the 284 all-zero force rows; AUPRC with 5 seeds (3 Dec)
4. ✅ Unit tests for both loaders on 3-row fixtures (no real data in tests) (3 Dec)

Findings so far (details in `docs/DATA_NOTES.md`): with a held-out threshold, robust z on
Bosch keeps 0.0595 false alarms overall but 0.27 in Aug 2020, and Isolation Forest is over budget
in every 2020–21 period, so per-period recalibration is still needed; ECOD failed the planted
control under period shift. Polito unsupervised baselines are near chance, so weld faults need
shape features or a supervised model. The first Day 1 numbers (calibration bias) are withdrawn.

Rest of weeks 1–2:

- ⬜ Welding-gun loader on the full files (after 🧑 download): cleaning rules, time-to-fault labels, split by gun
- ⬜ Welding baselines: robust z, Isolation Forest, ECOD; small TCN autoencoder in a notebook
- ⬜ Modbus mirror in the lab (pymodbus 3.16 `SimDevice` API) and Modbus read-only polling in the collector
- ⬜ Replay real welding streams (not only the simulator) through the lab at 10x speed
- ⬜ Per-period threshold recalibration with the ADWIN drift watch (Bosch finding)
- ⬜ Polito: curve shape features and a supervised baseline across car bodies
- ⬜ Merge cases across windows in `forgeguard watch` (`cases.builder.correlate`)
- **Exit check:** baseline table for HAI, Bosch and welding with mean ± 95% CI over 5 seeds at
  the fixed budget; the lab replays one gun for an hour without gaps.

## Phase 1B: attacks, command-vs-physics, triage (weeks 3–4)

- ⬜ Injection campaigns on real welding streams: 3 attacker levels x 4 fault kinds, labelled
- ⬜ Blind test set written by a classmate (scenarios we do not see)
- ⬜ Zeek + CISA ICSNPP in the full profile to log write sources (the stealthy level depends on it)
- ⬜ RQ1: setpoint-vs-measured features vs sensor-only features, same splits and budget
- ⬜ Triage model (logistic regression, then LightGBM) with Platt calibration; cost rule per tier
- ⬜ RQ2: coverage vs error with and without "cannot tell"
- ⬜ 🧑 Guide decision on the PIA-style agent-designed residuals option
- **Exit check:** RQ1 and RQ2 numbers on the blind set; setpoint writes detected within 10 s.

## Phase 2A: knowledge, retrieval, agents (weeks 5–6)

- ⬜ Knowledge index: ATT&CK for ICS, CISA advisories, manuals (local only, page citations, SHA-256 per chunk)
- ⬜ Hybrid retrieval: BM25 + embeddings + reranker with reciprocal rank fusion
- ⬜ LangGraph nodes (coordinator, security, maintenance, reporter) with a local LLM; budget 6 calls / 60 s
- ⬜ Tracing (MLflow or Langfuse); fixed pipeline kept as the baseline
- **Exit check:** every report cites only retrieved chunks or evidence ids; agents and pipeline both run on 50 cases.

## Phase 2B: hardening and evaluation (weeks 7–8)

- ⬜ Red-team set: 20 poisoned documents + MCP tool scans (garak / promptfoo) for RQ3
- ⬜ RQ4: false data injection effect on fault prediction, with and without the attack gate
- ⬜ RQ5: agents vs fixed pipeline (success, tool calls, time per case)
- ⬜ Faramondi external attack + fault check
- ⬜ Thesis write-up; every number copied from a results JSON (`research-integrity-reviewer` agent)
- **Exit check:** RQ1–RQ5 tables with 5 seeds and 95% CI; audit chain verified; guide review.
