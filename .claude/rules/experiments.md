---
paths:
  - "experiments/**"
  - "results/**"
  - "src/forgeguard/eval/**"
---
# Experiments and data

- Name the RQ (RQ1-RQ5) and record the dataset SHA-256 in every results JSON.
- Split by machine, gun, car body or time period. Never random rows. Use `forgeguard.eval.splits`.
- Fix the false-alarm budget (1 false case per machine per day) before looking at test results.
- 5 seeds; report mean and 95% CI and AUPRC, never AUROC alone. Include the light baselines.
- Every number in a doc or the thesis is copied from a named field of a results JSON.
- The welding-gun data is "car body-shop welding-gun data (Wang et al. 2024)", never "BMW".
- Raw data, manuals and the knowledge index are git-ignored. Polito data is CC BY-NC: research only.
