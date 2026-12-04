# Estimate Desk | Work package 03
2026-12-03 | Phase 4 exploratory analysis and structural sensitivity pilot, RFG-001.

## Run and inspect
- Open `exploratory_analysis.ipynb` (executed text outputs retained; HTML output omitted in the repository copy) in Jupyter; requires pandas, nbformat, nbclient and a Python kernel to rerun.
- `python eda.py` regenerates `eda_results.json` using only the standard library.
- `python -m unittest -v` runs 14 measurement and analysis tests on this snapshot.
- WP01/WP02 documentation, datasets and scripts are retained; source URLs are in `data/sources.csv`.

## Findings and limits
Eight resource price rows, four providers, two shingle providers and zero localized shingle rows. Price tiers from a single seller are not independent observations. Four broader installed-price ranges are excluded. Wage percentiles are summary statistics, not individual observations. No field productivity logs or comparable contractor quotes. No market price estimate is published. Raw observations retained without imputation. No cluster analysis, regression or confidence interval is justified yet.
New sources: Maryland DOL groups the three counties in Group 5 for prevailing wage research (S25); PG County public works roofer basic wage $33.56 and fringe $14.71 (S26, page 2, effective Feb 10 2026). These do not establish private residential RLR. A contractor's advertised $50–85 hourly range (S27) covers broader replacement activities in a different geographic context; excluded.
Sensitivity: assume RLR 40/60/80 USD per person-hour and effective yield 0.5/1/2 measured SQ per person-hour. These are hypothetical grid values, not fitted parameters, bounds or probability distributions. Use the WP02 bulk material scenario plus provisional equipment and nail allocation ($136.58/SQ rounded). No implicit zeros or estimated installed price; incomplete scope and potential additional costs. Different supplier, packaging, waste, labor and equipment assumptions change results. Full price cannot be inferred without independent scope-matched data.

## Research gates
- 4.1–4.4: initial unit/scope/missingness/dependence audit; not a complete cleaning pipeline for future raw data.
- 4.5–4.9: exploratory benchmark comparison and data sufficiency assessment complete for snapshot; local distributions and county comparison blocked.
- 5: no fitting until independent comparable quotes. Preserve provider groups and holdout observations before analysis; target 10 per county initially, exploratory only.
- 6: partial component calculation and conditional sensitivity only. Obtain actual labor cost/billing and activity-specific person-hours separately; avoid counting excluded activities and overhead twice.
- 7–9: no reconciliation, market premium inference, geographical price comparison or external validation yet.
- 2.8 remains pending; verify reference conditions, quantity conventions and assembly with uncle.

## Minimum field evidence to unblock
One anonymized completed job: measured roof area and pitch, invoices/receipts with units and actual material quantities, separately itemized labor/subcontractor charge and equipment, person-hours (direct/supporting/excluded tasks) if available, and final invoice. A lump sum without scope or hours does not identify RLR and yield separately. Independent quote evidence is still needed to infer a local market price. Use the existing outreach.md; no outreach sent, no client data uploaded. Check source usage rights before further redistribution.

## Repository snapshot
The consolidated WP03 research tree includes the previous two packages' files, not duplicate ZIPs. Earlier README files are historical snapshots. The current app is not connected to these experimental prices. See MASTER_PLAN.md and RESEARCH_NOTES.md for project context and status.

## Work package 04 update
See [README_WP04.md](README_WP04.md) for the new labor cost allocation and calibration model, statutory input research, synthetic examples, and seven passing new unit tests. No empirical local rate or productivity has been established. Run `python labor_model.py` to reproduce the experiment.

## Work package 05 update
See [README_WP05.md](README_WP05.md), [roofing catalogue](data/roofing_catalogue.csv), and [sample estimate](SAMPLE_ESTIMATE.md). Run `python roofing_estimate.py` to regenerate the fictional estimate and `python -m unittest test_roofing_estimate -v` for ten new tests. No approved pricing or production app changes.
