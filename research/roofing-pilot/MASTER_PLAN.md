# Estimate Desk master plan

Updated 2026-12-04. Status labels: [x] completed implementation/research step; [~] partial/provisional; [ ] pending; [!] blocked by missing evidence. None of the research pricing is approved for professional use.

## 1. Problem formulation and domain research
- [x] 1.1 Understand reported workflow
- [x] 1.2 Identify pain point: clear itemized documentation
- [x] 1.3 Study sample estimate (original private documents not in repo)
- [x] 1.4 Study Verisk pricing methodology
- [x] 1.5 Identify statistical methods
- [x] 1.6 Set geography: Prince George's, Montgomery, Frederick
- [ ] 1.7 Confirm insurer requirements and acceptable pricing
- [ ] 1.8 Identify most common repair activities
- [ ] 1.9 Establish professional accuracy criteria

## 2. Construction knowledge and activity catalogue
- [x] 2.1 Select RFG-001 pilot
- [~] 2.2 Define inclusions/exclusions; drafted
- [~] 2.3 Reference job size/pitch/complexity; drafted
- [x] 2.4 Measurement and conversion helpers; tests pass
- [~] 2.5 Resource components; catalogue expanded to 16 activities; local inputs missing
- [~] 2.6 First assembly drafted; expanded activity scope definitions and reviewed-quantity worksheet implemented; professional validation pending
- [~] 2.7 Productivity evidence located; local rate missing
- [ ] 2.8 Professional validation of definitions and quantities

## 3. Data acquisition and sampling
- [x] 3.1 Preliminary public source inventory
- [x] 3.2 Initial variable definitions
- [~] 3.3 Pilot sampling strategy; representative frame and holdout pending
- [x] 3.4 Material collection schema (resource_prices.csv)
- [x] 3.5 Labor collection schema and benchmarks
- [x] 3.6 Equipment collection schema (resource_prices.csv)
- [x] 3.7 Productivity log schema
- [x] 3.8 Comparable quote schema
- [x] 3.9 Reference jobs schema
- [~] 3.10 Eight resource observations; no store-confirmed local shingle prices
- [~] 3.11 Wage/benefit benchmarks; RLR unverified
- [!] 3.12 Actual activity-level productivity data
- [!] 3.13 Comparable independent installed quotes (zero)
- [~] 3.14 Source provenance recorded; broader usage rights not reviewed

## 4. Data preparation and EDA
- [~] 4.1 Normalize units
- [~] 4.2 Scope and price basis checks
- [~] 4.3 Missingness audit
- [~] 4.4 Dependence and duplication audit
- [~] 4.5 Distribution analysis; available resource comparisons only
- [ ] 4.6 Mean, median, variance and IQR for eligible market quotes
- [~] 4.7 Investigate exclusions and price differences
- [!] 4.8 Compare county-specific eligible prices
- [x] 4.9 Assess current snapshot sufficiency; no valid installed-price sample

## 5. Top-down statistical estimation
- [!] 5.1 Median baseline
- [ ] 5.2 Trimmed mean baseline
- [ ] 5.3 Density estimation
- [ ] 5.4 Clustering if justified
- [ ] 5.5 Cluster stability
- [ ] 5.6 Representative candidate price
- [ ] 5.7 Price distributions and sample counts

## 6. Bottom-up structural model
- [~] 6.1 Material consumption and cost/SQ scenario
- [~] 6.2 Equipment allocation scenario
- [~] 6.3 Wage/benefits evidence and 2026 statutory payroll inputs; actual burden and overhead missing
- [~] 6.4 Shared rate allocation and calibration methods implemented; actual local RLR blocked
- [~] 6.5 Identifiability identified; through-origin OLS and weighted-ratio synthetic experiment implemented and tested
- [~] 6.6 Pooled effective yield implemented; field calibration blocked
- [~] 6.7 Conditional labor cost and attributable-hours allocation implemented
- [~] 6.8 Partial combined resource cost ($136.58/SQ scenario)
- [x] 6.9 Nine-case sensitivity experiment plus annual cost allocation scenarios
- [ ] 6.10 Generalization across activities

## 7. Price reconciliation and uncertainty
- [!] 7.1 Compare comparable top-down and bottom-up prices
- [ ] 7.2 Investigate discrepancies
- [ ] 7.3 Market conditions residual
- [~] 7.4 Missing evidence gate: no price inferred
- [ ] 7.5 Confidence/prediction intervals where justified
- [ ] 7.6 Quantify uncertainty
- [ ] 7.7 Professional review/approval procedure

## 8. Geography and time
- [~] 8.1 Source leads and institutional labor market groupings
- [ ] 8.2 Test whether the counties form a common pricing market
- [ ] 8.3 Compare pooled vs county-specific estimates
- [ ] 8.4 ZIP/service-provider network grouping
- [ ] 8.5 Geographical modifiers
- [ ] 8.6 Historical material price indices
- [ ] 8.7 Price freshness/update rules
- [ ] 8.8 Demand shocks/drift

## 9. Experimental evaluation
- [ ] 9.1 Reserve independent providers/jobs and later dates before fitting
- [ ] 9.2 Compare median, cluster, structural and hybrid methods
- [ ] 9.3 MAE/RMSE
- [ ] 9.4 Signed bias
- [ ] 9.5 Geographic/temporal generalization
- [ ] 9.6 Error propagation and uncertainty
- [ ] 9.7 Compare against authorized actual costs
- [ ] 9.8 Professional validation
- [ ] 9.9 Document limitations and select model

## 10. Property representation and damage modelling
Existing release-candidate implementation, not field validated:
- [x] 10.1 Basic room geometry
- [x] 10.2 Interactive floor plan editor
- [x] 10.3 Photo documentation
- [ ] 10.4 Matterport/DocuSketch authorized imports
- [ ] 10.5 Expanded floors/rooms/components model
- [ ] 10.6 Separate damage cause/source/affected locations
- [ ] 10.7 Spatial relationships
- [ ] 10.8 Damage/material/activity ontology
- [~] 10.9 Standalone roofing geometry and quantity validation implemented; app integration pending
- [ ] 10.10 Field measurement validation
- [ ] 10.11 Professional scope validation

## 11. Financial documentation and software integration
- [x] 11.1 Core project/database
- [x] 11.2 Initial authentication/security implementation (not production audit)
- [x] 11.3 Editable library/CSV imports
- [x] 11.4 Reusable templates
- [x] 11.5 Revision history
- [x] 11.6 Initial PDF/CSV reports
- [x] 11.7 Initial app integration
- [~] 11.8 Separate removal/replacement activities and user-supplied rate components in research estimator; app integration pending
- [~] 11.9 Experimental material tax and selectable markup basis in standalone worksheet; rules and app integration pending
- [ ] 11.10 Invoice vs estimate distinction
- [ ] 11.11 Inspectable assembly UI
- [~] 11.12 16 original roofing activity definitions; review and app integration pending
- [ ] 11.13 Integrate approved pricing catalogue only
- [ ] 11.14 Expose evidence, assumptions and uncertainty
- [~] 11.15 Existing copied line prices; verify complete snapshot behavior
- [ ] 11.16 Professional approval workflow
- [ ] 11.17 Reproduce benchmark financial calculations

## 12. Real-world testing and deployment
- [~] 12.1 Fictional 11-line estimate generated; actual anonymized reconstruction pending
- [ ] 12.2 Reconstruct anonymized water damage job
- [ ] 12.3 Side-by-side workflow test
- [ ] 12.4 Review report clarity/completeness
- [ ] 12.5 Confirm insurer requirements
- [ ] 12.6 Validate financial math and rounding against benchmark
- [ ] 12.7 Combined browser/security testing
- [ ] 12.8 Private hosting and backups
- [ ] 12.9 Professional approval before use
- [ ] 12.10 Feedback and price verification process

## Milestones and next action
1. One defensible price: blocked on real scope-matched evidence.
2. Complete roofing estimate: pending.
3. Three-county pricing model: pending.
4. Professionally validated app: pending.

Parallel tracks: A pricing research; B property/geometry; C construction/damage knowledge; D transparent documentation. Continue B/C/D with authorized data while A obtains independent evidence. Immediate focus: complete task 2.8, request anonymized actual job cost/time records, and obtain comparable supplier/contractor quotes. No outreach sent. No customer documents in this public repository. No estimated market price published.

## WP04 progress (2026-12-03)
Added [labor allocation and calibration](README_WP04.md), seven new tests, 2026 payroll-rule source table, two empty private-data collection schemas and synthetic experiment outputs. No empirical fitted rate or yield. Next: collect actual cost-pool and activity hours, or authorized subcontractor cost; continue practical invoice/report development independently. Work is on main; no deployment.

## WP05 progress (2026-12-04)
[Expanded catalogue and standalone estimator](README_WP05.md): 16 activities, simple gable geometry, explicit scope and rate validation, component-level cost arithmetic, 10 new passing local tests. Fictional sample total $11,591.40 under stated demonstration policy. No local price calibration, verified tax policy or production integration. Next: roofing square unit, component price snapshots, revision/report compatibility and configurable financial calculation policies; collect real scope-matched evidence and professional review in parallel.
