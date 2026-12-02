---
description: Measure a newly downloaded dataset before any model uses it
argument-hint: "<path to file> [--time col] [--label col] [--group col]"
---
Load the `forgeguard-dataset-check` skill, then run
`python -I scripts/check_dataset.py $ARGUMENTS`.
Compare the output with the dataset's paper or README, list every mismatch, propose cleaning
and split rules, and add a short section to `docs/DATA_NOTES.md` with an access record.
