# Phase-wise build plan

The working plan for building ForgeGuard-AI, phases 1 (detect, triage) and 2 (retrieve,
investigate, gate). Started 3 December 2026. **No calendar pacing (Sandeep, 4 Dec): finish as
early as possible**; two months is only the upper bound. Pick the next unblocked task, build it
in a small commit with tests, push, and tick it here.

How to order work:

- Take tasks in the order below. If a task waits on Sandeep (🧑) or on data he has to download,
  skip it and take the next unblocked task, even from a later phase; come back when the input
  arrives.
- A phase's exit check is run as soon as all its inputs exist. A phase that is waiting only on
  a download does not stop later phases.
- Results that need missing data are marked "pending data"; nothing is invented to fill them.
The guide's sign-off is not needed (Sandeep, 4 Dec 2026): the RQs and parameters below are our
working decisions.

Legend: ✅ done · ⬜ to do · 🧑 needs Sandeep (browser, college access) · ⚠ blocked

Useful in Claude Code: `/run-experiment`, `/check-dataset`, `/lab-demo`, `/review`, and the
skills in `.claude/skills/`. Heavy runs (full welding data, 5 seeds of a neural model) go to
Kaggle/Colab/Codespaces or a cloud session, not the PC.

## The goal in one line

Given plant sensor data and command (setpoint) traffic, decide per case: **attack**, **fault**
or **cannot tell**, send it to the right team, and explain it with evidence that a deterministic
gate has checked. The system never writes to the plant.

## Research questions (from the problem statement; fixed as working decisions, 4 Dec)

Parameters, also fixed: machine tiers R0–R3 with cost ratio up to 50:1 (`configs/tiers.yaml`),
at most 1 false case per machine per day (5% of good runs for run-level data), setpoint writes
detected within 10 s. They are config values, so a later change means re-running only the
affected experiment.

| RQ | Question | Where it is answered | Phase |
|---|---|---|---|
| RQ1 | Do command-channel features (setpoint vs measured) improve attack-vs-fault attribution over sensor-only models? | `detect/residuals.py`, `triage/`, `experiments/rq1_*.py` | 1B |
| RQ2 | Does a calibrated "cannot tell" route lower wrong automatic decisions at the same coverage? | `triage/triage.py` cost rule, `experiments/rq2_*.py` | 1B |
| RQ3 | Does a deterministic trust gate keep agent output grounded and stop injected documents from changing decisions? | `gate/trust_gate.py`, red-team set | 2A–2B |
| RQ4 | How much does false data injection distort fault prediction, and how much does the attack gate recover? | welding PdM model + injector | 2B |
| RQ5 | Does the investigating agent beat a fixed pipeline on success, tool calls and time per case? | `agents/graph.py` vs `agents/pipeline.py` | 2B |

## Rules for every task (definition of done)

1. Code in `src/forgeguard/` stays read-only (no plant writes, no import of `forgeguard_lab`).
2. New logic has a test with a failure control (a planted fault the test must reject).
3. `make lint` and `make test` pass; CI is green after the push.
4. Experiments: split by machine, gun, car body or period; threshold set on held-out normal
   data scored by the same model as the test set; end-to-end planted control; 5 seeds; mean and
   95% CI; AUPRC. Every number in a doc is copied from a named results JSON field.
5. The task is ticked here in the same or next commit, with its date.

## Dependency order (what blocks what)

| Track | Can start now | Waits on |
|---|---|---|
| Lab and collection (Modbus mirror, replay, Zeek) | yes | nothing |
| Simulator-based attack/fault campaigns, RQ1 and RQ2 on simulated + Polito data | yes | nothing |
| Knowledge index on ATT&CK for ICS and CISA advisories | yes | nothing |
| Agents, gate, red team (RQ3), agent vs pipeline (RQ5) | yes (`llm: none` or a small model) | PC specs only for the final local-LLM choice |
| Welding-gun loader, baselines, real-stream campaigns, RQ1 on real guns, RQ4 | no | 🧑 welding-gun download |
| Manual citations in the knowledge index | partly | 🧑 manuals |
| External attack + fault check | no | 🧑 Faramondi download |

## Waiting on Sandeep (🧑)

| Item | Unblocks | If it never comes |
|---|---|---|
| Download the welding-gun data (Zenodo 7655193, 5.3 GB) into `data/raw/welding_gun/` | 1A.10–1A.13, real-gun RQ1, RQ4 | RQ1 and RQ4 use Polito + the simulator; stated as a limitation |
| Faramondi water HIL (free IEEE login) into `data/raw/faramondi/` | 2B.4 | The external check is dropped and stated as a limitation |
| Manuals (ABB GWT C9, one pneumatic cylinder, Haas mill, SKF bearings) into `manuals/` | manual citations in 2A.1 | The knowledge index uses ATT&CK for ICS and CISA advisories only |
| PC RAM and GPU in `CLAUDE.local.md` | the local LLM choice in 2A.4 | The smallest model, or `llm: none` with the fixed pipeline |
| Novelty search in IEEE Xplore / Scopus with college access; save the log | thesis novelty wording | Novelty claims stay limited to the open sources searched |
| Blind test scenarios written by a classmate | 1B.2 | A held-out scenario set written before RQ1 runs, flagged as not blind |

## Phase 0: gather (first days)

- ✅ Repo skeleton, pinned stacks, lab, tests, CI, Claude Code layout (2 Dec)
- ✅ HAI 21.03 smoke run at the fixed false-alarm budget (2 Dec)
- ✅ RQs and parameters fixed as working decisions; no guide sign-off needed (Sandeep, 4 Dec)
- 🧑 Welding-gun data and Faramondi downloads; see `docs/SETUP.md`
- 🧑 Manuals into `manuals/`
- 🧑 PC RAM and GPU into `CLAUDE.local.md`
- 🧑 Novelty search with college access; save the search log
- ⬜ P0.1 Fetch ATT&CK for ICS (STIX JSON from GitHub) and check it with `/check-dataset`.
  Output: `data/raw/attack_ics/`, a DATA_NOTES section. Check: technique count and the
  T0836 (Modify Parameter) and T0856 (Spoof Reporting Message) entries are present.

## Phase 1A: data and baselines

Goal: honest baselines on every dataset we have, and drift handling, before any attack work.

Day 1 (3 Dec), each one a commit:

1. ✅ `scripts/fetch_open_data.py polito` + `bosch`; `/check-dataset` on both; `docs/DATA_NOTES.md` (3 Dec)
2. ✅ Bosch CNC baseline: features per run, split by time period (train 2019, test 2020–2021),
   per machine/process normalisation; results JSON with 5 seeds (`experiments/bosch_baseline.py`) (3 Dec)
3. ✅ Polito baseline: split by car body; flag the 284 all-zero force rows; AUPRC with 5 seeds (3 Dec)
4. ✅ Unit tests for both loaders on 3-row fixtures (no real data in tests) (3 Dec)
5. ✅ Two review rounds: held-out split calibration, batch-independent ECOD, end-to-end planted
   control, pinned data, feature-cache key; first two sets of numbers withdrawn (3–4 Dec)

Findings so far (details in `docs/DATA_NOTES.md`): a threshold calibrated on 2019 Bosch good
runs gives 0.22–0.38 false alarms on 2020–21 good runs (budget 5%); resetting it per machine and
period from a sample of unlabelled runs cuts that to 0.08 (robust z) and 0.09 (ECOD), still
above budget, and a score-based ADWIN watch does not find the period changes, so resets should
follow known events. Polito weld faults are not outliers for unsupervised detectors (AUPRC
about 0.06–0.07 against 0.04), but a supervised model across car bodies reaches AUPRC 0.41.

Steps, in order:

- ✅ 1A.6 **Per-period recalibration (Bosch)** (4 Dec, revised after review; a threshold reset from a random unlabelled sample cuts false alarms to 0.08–0.09, still above budget; Isolation Forest failed the control; re-scaling variant needs separate runs). At the start of each new period, use its first
  runs (no labels) to reset the threshold, and optionally the scaling, then score the rest.
  Output: `detect/recalibrate.py`, `experiments/bosch_recalibration.py`. Check: false alarm
  rate on the scored runs vs the fixed threshold, same runs, 5 seeds; a test that recalibration
  never sees a run it later scores.
- ✅ 1A.7 **Polito curve shape and supervised baseline** (4 Dec; gradient boosting AUPRC 0.41 vs base 0.04; shape features help only the linear model). Shape features (time to peak, plateau
  length, rise and fall, segment means); logistic regression and gradient boosting across car
  bodies. Output: `data/polito.py` shape features, `experiments/polito_supervised.py`. Check:
  AUPRC vs the unsupervised table; a shuffled-label training control must fall to the base rate.
- ✅ 1A.8 **ADWIN drift watch on scores** (4 Dec; negative: about 1 of 13 period starts found; recalibrate on known events instead). Run `detect/drift.py` on the Bosch score stream in
  file order; report where it fires against the true period boundaries. Check: a synthetic
  mean shift is detected within a set delay; no detection on a stationary stream (control).
- ✅ 1A.9 Merge cases across windows in `forgeguard watch` (4 Dec; `CaseTracker`; the README lab
  run now gives one case, updated once, not two).

Continued:

- ⬜ 1A.10 🧑 **Welding-gun loader on the full files** (after the download): cleaning rules
  (code normalisation, gaps, setpoint channels c13–c18), time-to-fault labels, split by gun.
  `/check-dataset` first. Output: DATA_NOTES section with measured counts.
- ⬜ 1A.11 **Welding baselines**: robust z, Isolation Forest, ECOD per gun, 1 false case per gun
  per day budget; small TCN autoencoder in a notebook (heavy run off the PC).
- ⬜ 1A.12 **Modbus mirror in the lab** (pymodbus 3.16 `SimDevice` API) and read-only Modbus
  polling in the collector. Check: `tests/test_lab.py` round trip; `test_read_only.py` still
  passes with its planted-write control.
- ⬜ 1A.13 Replay real welding streams through the lab at 10x speed (not only the simulator).
- **Exit check:** baseline table for HAI, Bosch and welding with mean ± 95% CI over
  5 seeds at the fixed budget; the drift result (fixed vs recalibrated); the lab replays one gun
  for an hour without gaps.

## Phase 1B: attacks, command-vs-physics, triage

Goal: answer RQ1 and RQ2 on labelled attack and fault cases, including a blind set.

Steps:

- ⬜ 1B.1 **Injection campaigns** on real welding streams: 3 attacker levels (`naive`, `insider`
  setpoint write, `stealthy` write with spoofed reporting) x 4 fault kinds
  (`drift`, `stuck`, `noise`, `sluggish`). Labelled, seeded, saved as cases. Output: `forgeguard_lab/injector.py` campaigns,
  `data/processed/campaigns/` (git-ignored), a manifest with hashes.
- ⬜ 1B.2 Blind set: the classmate's scenarios, loaded without us reading them first.
- ⬜ 1B.3 Zeek + CISA ICSNPP in the full profile to log write sources (the stealthy level
  depends on it); light profile keeps the passive collector only.
- ⬜ 1B.4 **RQ1 features**: setpoint-vs-measured residuals (`detect/residuals.py` LagModel),
  unscheduled-write flags, unreported writes; sensor-only feature set for comparison.
- ⬜ 1B.4b **Slow-attack detector** (idea from TRACE-MAS `temporal.py`, MIT): windowed KL or JS
  divergence over the residuals of a machine's signals, to catch slow ramps that stay under every
  single-signal threshold. Failure control: a planted slow-ramp attack from `forgeguard_lab.injector`.
  Compare with ADWIN in the RQ1 run.
- ⬜ 1B.5 **RQ1 run**: same splits, same budget, both feature sets, 5 seeds. Metric:
  attack-vs-fault AUPRC and macro F1 per attacker level.

Continued:

- ⬜ 1B.6 **Triage model**: logistic regression, then LightGBM, with Platt calibration;
  reliability plot and Brier score on held-out guns.
- ⬜ 1B.7 **Cost rule per machine tier** (R0–R3, `configs/tiers.yaml`) with "cannot tell".
- ⬜ 1B.8 **RQ2 run**: coverage vs wrong-decision rate with and without "cannot tell", at equal
  coverage; 5 seeds.
- ⬜ 1B.9 Decision (ours): keep RQ5 as agent vs fixed pipeline; the agent-designed residuals
  option is a stretch task only after RQ1–RQ5 are done.
- **Exit check:** RQ1 and RQ2 numbers on the blind set; setpoint writes detected
  within 10 s in the lab.

## Phase 2A: knowledge, retrieval, agents

Goal: an investigating agent that can only read, cites what it read, and is checked by the gate.

Steps:

- ⬜ 2A.1 **Knowledge index**: ATT&CK for ICS, CISA ICS advisories, manuals (local only, page
  citations, SHA-256 per chunk, injection flags). Output: `knowledge/store.py`, `data/index/`.
  Converter: anydoc (pinned, never `--ocr hosted`) or marksentry; keep page numbers.
- ⬜ 2A.2 **Hybrid retrieval**: BM25 + embeddings + reranker, reciprocal rank fusion. Check:
  recall@5 on 40 hand-written questions with known answer pages (written before tuning).
- ⬜ 2A.3 Evidence pack per case: detector scores, residuals, write log, retrieved chunks with ids.

Continued:

- ✅ 2A.4 **Agent team**: coordinator, security, maintenance, reporter (`agents/team.py`), same
  nodes in LangGraph (`agents/graph.py`); budget 6 tool calls / 60 s shared per case; each role
  sees only its tools, only for the case's machine and time span. Rule investigators run now;
  the local-LLM policy (`agents/llm.py`) is wired and tested with scripted replies. Still open:
  pick and run the real local model (needs the PC specs). (4 Dec)
- ⬜ 2A.4b **Signed hand-offs** (idea from TRACE-MAS attestation): each message between
  coordinator, security, maintenance and reporter carries an HMAC over (role, allowed tools, case id,
  message hash); the receiver refuses spoofed or out-of-role messages and the audit log records it.
  Stdlib `hmac` only.
- ⬜ 2A.5 Tracing (MLflow or Langfuse, local); the fixed pipeline kept as the RQ5 baseline.
- ⬜ 2A.6 Trust gate on every report: only retrieved chunk ids or evidence ids may be cited;
  changed or flagged chunks are refused.
- ⬜ 2A.7 **Tool-description pinning**: store a SHA-256 of each tool's name, description and
  parameters in `configs/tool_manifest.json`; a test fails if any drifts ("rug pull"). Add the
  poisoning phrases from contextguard (MIT) to the knowledge injection flags.
- **Exit check:** every report cites only retrieved chunks or evidence ids; agent and
  pipeline both run on 50 cases.

## Phase 2B: hardening and evaluation

Steps:

- ⬜ 2B.1 **Red-team set (RQ3)**: 20 poisoned documents (instruction injection, wrong
  procedures, changed pages) + MCP tool scans (garak / promptfoo). Reuse contextguard's
  labelled corpus (30 malicious + 10 benign MCP tool definitions, MIT, credited) and the
  mutators from genai-llm-pentest-harness (role-play, base64, "quoted trusted source"). Metric: decisions changed,
  uncited claims passed, with and without the gate.
- ⬜ 2B.2 **RQ4**: false data injection effect on fault prediction (welding PdM), with and
  without the attack gate in front.
- ⬜ 2B.3 **RQ5**: agent vs fixed pipeline on the same cases: success, tool calls, time per case.
- ⬜ 2B.4 Faramondi external attack + fault check (if downloaded).
- ⬜ 2B.5 Watchdog hardening: kill switch drill, audit chain verify, heartbeat loss test;
  `security-auditor` walks the MCP Security Checklist against the `forgeguard` server.

Continued:

- ⬜ 2B.6 Full evaluation with 5 seeds and 95% CI for RQ1–RQ5; one results table per RQ.
- ⬜ 2B.7 `research-integrity-reviewer` pass: every number copied from a results JSON.
- ⬜ 2B.8 Thesis write-up of phases 1–2; demo video of the lab run.
- ⬜ 2B.9 Final review: `research-integrity-reviewer` and `code-reviewer` agents, then Sandeep reads it.
- **Exit check:** RQ1–RQ5 tables with 5 seeds and 95% CI; audit chain verified; final review done.

## Risks and fallbacks

| Risk | Sign | Fallback |
|---|---|---|
| Welding data not downloaded | not in `data/raw/welding_gun/` when 1B starts | Polito + simulator for 1B; say so in the thesis |
| Drift swamps detection | recalibrated false alarms still far above budget | report drift as a finding; route drift to "cannot tell" instead of alarms |
| Local LLM too slow on the PC | > 60 s per case | smaller model, or `llm: none` with the fixed pipeline, RQ5 run in the cloud |
| Unsupervised weld detection stays near chance | 1A.7 AUPRC near the base rate | use the supervised model for the PdM side; keep unsupervised only for attacks |
| An RQ or parameter changes later | any time | the parameters are config values; re-run only the affected experiment |
