# Estimate Desk | Research work package 01

Date: 2026-12-03. Scope: master plan tasks 2.4–2.7, pilot RFG-001, Montgomery, Prince George's and Frederick counties, Maryland. Research prototype, not an approved estimating price list.

## Status
- 2.4: implemented geometry/quantity and cost helper functions; nine unit tests pass. Independent field measurements not yet tested.
- 2.5: initial resource components identified; actual required equipment, local prices, and conditions remain unverified.
- 2.6: first assembly drafted; not approved for commercial use.
- 2.7: productivity evidence located; no defensible local effective yield or supporting-event fraction established.
- 2.8: professional confirmation pending.

## Run
Python 3, standard library only. From this directory:

    python3 -m unittest -v
    python3 measurements.py

## Contents
- `reference_job.json`: provisional standardized scenario, not an observed job or typical county average.
- `data/activity_catalogue.csv`, `data/assembly.csv`: original activity and resource definitions.
- `data/evidence.csv`, `data/sources.csv`: externally sourced evidence with scope and restrictions. Wage estimates, national benefit averages and study examples are not independent local installed price observations.
- `data/data_dictionary.csv`: variables and unit conventions.
- `data/market_quotes.csv`, `data/productivity_log.csv`, `data/resource_prices.csv`: empty collection schemas. No fabricated observations.
- `measurements.py`, `test_measurements.py`: research-only functions and tests.

## Key calculations
Physical SQ = measured sloped surface area / 100. If the input is horizontal projected area of a plane, sloped area = horizontal area * sqrt(1 + (rise/12)^2). Never apply pitch adjustment twice. Material purchasing quantity is separate from approved billable quantity. Example: 2,000 sqft, assumed 10% waste, 3 bundles per 100 sqft nominal -> 66 bundles; using the inspected 98.4 sqft coverage for a group of 3 -> 68 bundles under average-coverage approximation. Packaging mix, actual product instructions and purchasing rules must be checked. A requirement for complete groups could change the count. The waste fraction is illustrative, not a default recommendation.

Effective yield = measured SQ / (direct person-hours + attributable supporting person-hours). If direct yield and supporting fraction are measured independently and consistently, Y = D * (1-s). Do not discount an already effective yield a second time. Do not include time for separately priced tasks. One crew-hour is not one person-hour unless the crew has one worker.

Bottom-up cost = M + E + RLR/Y, using compatible measured-SQ and person-hour bases. RLR must include relevant wage, burden and labor overhead, without duplicate costs. Do not assume missing inputs zero. Top-down observations must have comparable scope, job conditions and tax/markup treatment. No market price estimated yet.

## Evidence finding: productivity
Arnold (2016), section 3.1, gives example yields of 4.89 SQ/person-hour for nailing-only work and 0.611 SQ/person-hour for a broader whole project. They are not interchangeable, nor do they establish a direct/effective pair for our scope. Whole-project scope includes separately priced activities. Neither is a Maryland market estimate. Do not infer a supporting fraction from their ratio. Obtain time logs for field shingle installation and its attributable supporting work.

## Next action
Collect actual material and equipment quotes for specific suppliers/locations, then seek comparable contractor quotations and authorized job records. Verify product scope, price basis and date. Use BLS wage statistics as contextual evidence only, not full retail labor rate. Reserve independent providers/jobs for later validation before fitting any pricing models.

## Questions for professional review (batch under task 2.8)
1. Does the RFG-001 scope match your usual line item? Are sealant, setup, safety equipment or disposal accounted for elsewhere?
2. What product and nail specification do you typically use? How are material waste, purchased bundles and billable SQ handled?
3. Is the 20 SQ, one-story, 4:12 gable reference a useful comparison scenario?
4. Can you provide anonymized job records for field shingle work: measured SQ, crew roles/hours, separately priced tasks, material receipts and actual charges?
5. What are your labor cost and markup conventions? What pricing evidence and documentation do reviewers require?

No repository or production application was modified. No client records included. All source URLs appear in data/sources.csv.
