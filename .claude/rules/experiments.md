---
paths:
  - "experiments/**"
  - "results/**"
  - "src/forgeguard/eval/**"
---
# Experiments and data

- Name the RQ (RQ1-RQ5) and record the dataset SHA-256 in every results JSON. Dataset baselines
  that answer no RQ use `"rq": "baseline (Phase 1A, no RQ)"`; never present them as RQ evidence.
- Set thresholds on held-out normal data scored by the same fitted model that scores the test
  set, and add an end-to-end control that can fail (`forgeguard.eval.controls`).
- Split by machine, gun, car body or time period. Never random rows. Use `forgeguard.eval.splits`.
- Fix the false-alarm budget (1 false case per machine per day) before looking at test results.
  Run-level data with no timeline (Bosch runs, Polito welds) uses 5% of good runs or welds.
- 5 seeds; report mean and 95% CI and AUPRC, never AUROC alone. Include the light baselines.
- Every number in a doc or the thesis is copied from a named field of a results JSON.
- The welding-gun data is "car body-shop welding-gun data (Wang et al. 2024)", never "BMW".
- Raw data, manuals and the knowledge index are git-ignored. Polito data is CC BY-NC: research only.
