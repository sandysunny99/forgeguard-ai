---
name: "forgeguard-dataset-check"
description: "Use when checking a new or downloaded dataset for ForgeGuard-AI: measure its real schema, rate, labels, gaps and licence before using it."
---

# ForgeGuard dataset check

Check a dataset's real files before any model uses it. Record what was opened and what was not.

## Steps

1. **Find the source.** Note the record page, DOI, paper, licence and version. Prefer the newest version (for example Zenodo `/latest`). Note if a site blocks downloads; ask the user to download in a browser into `data/raw/<dataset>/` (never commit it).
2. **Download a sample into its own empty folder** in the scratchpad. Keep scripts in a different folder. Run Python with `-I`.
3. **Measure, don't guess:**
   - shape, column names, data types (cast mixed float32/float64)
   - time step and gaps (count steps that are not the nominal step)
   - label columns: values, counts, positive rate, episode count and length
   - empty cells, all-zero rows, constant columns
   - date range compared with the README
   - groups that could leak (machine, gun, car body, time period, recording) and their label rates
4. **Compare with the paper or README.** List every mismatch (column meaning, dates, counts, code names).
5. **Write the result** into the real-data check doc and its md copy: a table of measured values, the cleaning rules it needs, the split rule (by machine/period/group, never random), and an access record (opened and measured / read in full / page only / blocked).
6. **Never** call a site's metadata a measurement. Label each fact: measured, read in full, page only, or reasoning.

## Output

A short section per dataset: summary table, what it means for ForgeGuard, checks still needed, access record.