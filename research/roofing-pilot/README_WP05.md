# WP05 | Expanded roofing catalogue and financial worksheet
2026-12-04. Tasks 2.5–2.6, 10.9, 11.8, 11.12. Standalone research code, not live app integration or validated repair recommendations.

## Run
From this directory: `python -m unittest test_roofing_estimate -v` (10 new tests passed locally); `python roofing_estimate.py` regenerates sample_roof_results.json and SAMPLE_ESTIMATE.md.

## Activity design
data/roofing_catalogue.csv extends the pilot to 16 original activities, including removal, installation, accessories, decking, incremental labor and debris disposal. The earlier activity_catalogue.csv preserves the more detailed initial RFG-001 definition. Component distinctions informed by these manufacturer pages, accessed 2026-12-04:
- https://www.gaf.com/en-us/plan-design/homeowner-education/roof-parts
- https://www.owenscorning.com/en-us/roofing/install-instructions/duration-series
- https://www.gaf.com/en-us/blog/your-home/how-to-install-roof-shingles-a-step-by-step-guide-b114ddef-bb71-442f-b56b-f4eba98e59aa
Manufacturer documentation is not a price catalogue, a local code assessment or proof that a repair is required. Inclusion/exclusion and billing conventions are provisional and need professional review.

## Quantity workflow
Simple gable: two equal rectangular planes, 40 ft eave and 25 ft already-sloped rafter per plane, giving 20 measured SQ, 80 LF eaves, 100 LF rakes, 40 LF ridge. Sample includes one fictional pipe flashing; it is separate from the standardized quotation reference job. Every activity requires an explicit reviewed quantity; zero means excluded, not missing. Rates must match exactly the selected activities, with source and all material/labor/equipment costs supplied. Positive quantities are not inferred automatically from damage. Model assumes one existing layer; does not cover all roof geometries, multiple layers, all flashings or scope exceptions. Starter and drip edge checked against perimeter; caps checked against ridge+hip lengths; vents checked against ridge. Underlayment and barrier coverage above total surface requires overlap review; the aggregate check cannot prove that smaller areas do not overlap. Concurrent steep/high adjustments require a nonduplication note, but professional review remains necessary. No automatic steep/high thresholds or claim eligibility inferred. Geometry is supplied separately; accurate measured lengths and spatial coverage require verification.

## Financial example
All sample rates fictional. No rate from an insurer or existing proprietary price catalogue used. 11 selected activities, direct subtotal $9,400.00, materials $4,325.00, illustrative material tax 6%=$259.50, independent illustrative 10% overhead and 10% profit on direct+tax ($965.95 each), total $11,591.40. This is a demonstration policy, not a statement of Maryland tax law or insurer rules. Component totals rounded to cents (half up) before summing; may differ by a cent from quantity times summed unit rate for fractional quantities. Document and validate the rounding policy before real use. Measured, billable and purchased quantities must be distinguished; sample uses measured-area billing. No rate is generated from missing data. Do not import fictional rates into the approved library.

## Application gap and next steps
Current Django units include sq ft, lin ft, each and job but not roofing square. Current financial arithmetic applies tax, overhead and profit independently to the direct subtotal and does not retain line component amounts. The standalone worksheet intentionally tests a different explicitly selected policy without changing existing app behavior. Integrate roofing units and immutable component price snapshots, then configurable tax/markup and rounding policies, with migrations, revision/report compatibility and financial regression tests. Obtain professional confirmation before using in invoices; actual local market rates, labor hours, quotes and client records remain missing. Repo is public: keep any real job data private. No outreach, deployment or app price-library changes.
