---
name: "forgeguard-experiment-run"
description: "Use when running or reporting any ForgeGuard-AI detection, triage or PdM experiment, so results are honest and comparable."
---

# ForgeGuard experiment run

## Before running

- Name the RQ (RQ1–RQ5) and the dataset version (file hash or record id).
- Use the `light` config for first runs (sample of machines), `full` only once the pipeline is right. Heavy runs go to the cloud session or a free notebook, not the user's PC.
- Split by machine, gun, car body or time period. Never a random split across one machine's data.
- Fit thresholds on training normal data only. Fix the false-alarm budget (default: at most 1 false case per machine per day) before looking at test results.

## Running

- 5 seeds minimum. Save a results JSON per run: config, seed, dataset hash, metrics, false alarms per machine per day, runtime and memory.
- Always include the light baselines (Isolation Forest, ECOD, small TCN autoencoder) beside any new method.
- Add one failure control: a run that must fail (for example labels shuffled, or attack injection turned off) and check that it does.

## Reporting

- Report mean and 95% confidence interval over seeds, at the fixed false-alarm budget. Add VUS-PR or AUPRC; never AUROC alone for rare events.
- Copy every number from a named field of a results JSON.
- Say what was not run. A run that was cut off is not a result.
- Charts follow the dataviz skill.