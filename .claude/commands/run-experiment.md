---
description: Run a ForgeGuard experiment the honest way and summarise its results JSON
argument-hint: "<experiment script> [args]"
---
Load the `forgeguard-experiment-run` skill first.

1. State the RQ, the dataset files and their SHA-256, the split rule and the false-alarm budget
   before running anything.
2. Run `python experiments/$ARGUMENTS`. Heavy runs (full welding data, 5 seeds of a neural model)
   belong in a notebook or cloud session, not on the user's PC: say so instead of running them.
3. Check the failure control in the output (shuffled labels or injection off) behaved as expected.
4. Summarise from `results/.../summary.json` only: mean ± 95% CI per metric, copied field by field.
5. Say what was not run.
