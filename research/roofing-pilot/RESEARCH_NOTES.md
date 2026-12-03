# Research foundation

Independent research for Estimate Desk; not a reproduction of proprietary prices or a verified account of Verisk's internal algorithms. Based on the Pricing Research Methodology excerpts studied in the project and the work-package findings.

## Price formation
- Bottom-up: estimate necessary materials, labor, equipment and consumption per defined unit. Top-down: ask independent providers what the comparable installed service costs. Recent submitted estimates are a distinct source, not necessarily invoices or payments.
- Competitive markets can concentrate comparable prices, but quality, availability and specialization create differences. Sampling design and comparable scope matter before any statistics.
- Verisk describes identifying the largest price cluster and choosing a representative price. The exact algorithm, weighting and representative statistic are undisclosed. Median and trimmed mean are candidate baselines; clustering is conditional on adequate evidence.
- Default prices copied into returned estimates can create circular evidence; hold out genuinely independent quotes and actual costs where available.
- Distinguish provider network size, surveys per month and returned estimates per day. These counts are not independent observations of one target.
- Retail labor rate (RLR) includes wage, labor burden and labor overhead. Common activities with known productivity and nonlabor inputs may inform a shared rate; direct hourly-rate surveys can also inform it. Market premiums can confound the inverse calculation. RLR and yield cannot both be recovered from their ratio alone.
- Direct yield D is output per productive person-hour. Supporting fraction s represents attributable non-direct time. Effective yield Y = D*(1-s). Labor cost/unit = RLR/Y. Measure or estimate both on the same scope and person-hour basis. Item assemblies specify included work, materials, consumption, equipment, trades and productivity.
- Bottom-up B = M + E + RLR/Y. If top-down P exceeds B on a compatible basis, the positive residual P-B may be recorded as market conditions; it is not proof of a particular causal mechanism or automatically profit. Negative residuals require investigation rather than forcing a price.
- Verisk emphasizes localized market research over broad demographic modifiers. Provider service areas may cross ZIP and county borders; county pooling is a hypothesis to test, not an assumption of price equality. A national benchmark multiplied by a local index is an alternative method; test against direct evidence.
- Prices vary over time, particularly under demand shocks. Record observation dates and source conditions. Published catalogue versions should not change previous approved estimates.
- Independent verification: inspect disputed rates, collect further comparable evidence and review before update. A stated 95% confidence level alone does not establish margin of error, sample size or individual job accuracy.

Reference: [Verisk Pricing Research Methodology](https://integration.verisk.com/4a2266/siteassets/media/downloads/property-estimating/pricing-research-methodology.pdf). Exact proprietary clustering and RLR estimation procedures are not disclosed in the studied excerpts.

## Physical world to financial document
Damage mechanism, source location, affected location, material/component, observation, repair activity and measurement are separate entities. A water leak is not confined to a bathroom; adjacency, above/below and shared assemblies can prompt inspection, but do not prove hidden damage. Preserve supporting evidence and distinguish proposed from performed work. Matterport and DocuSketch may provide authorized photos, scans, measured plans and links; actual export permissions and integration access remain unverified.

Two pipelines converge on an approved line item:
1. Property capture -> evidence -> reviewed scope -> measured/billable quantity Q.
2. Market/resource evidence -> comparable data -> statistical estimation and resource model -> reviewed unit rate P.
Then sum Q*P using deterministic currency arithmetic; apply only applicable, documented tax and markup rules and adjustments. Distinguish invoice from estimate. Preserve provenance, revisions and professional approval. The application can use independently supplied prices without waiting for statistical price research.

## Statistical research sequence
Define estimand and scope -> sampling and acquisition -> normalize and audit -> EDA -> robust top-down estimation and independent structural bottom-up model -> discrepancy and uncertainty analysis -> grouped/temporal validation -> reviewed versioned rates -> monitor drift.

Evaluate median, trimmed mean, clustering (if justified), bottom-up and hybrid candidates using independent providers and dates. Compare MAE, RMSE, signed bias, and uncertainty; validate actual costs separately from quoted prices. Do not confuse confidence intervals for population summaries with prediction intervals for jobs. Report observed ranges and sample counts if inference is unjustified. Sensitivity analysis identifies inputs worth researching; scenario grids are not confidence bounds.

## Current pilot
Prince George's, Montgomery and Frederick counties, Maryland. RFG-001 is field shingle supply and installation on prepared substrate. Reference conditions: 20 measured SQ, 4:12 simple gable, one story, ordinary access, provisional 10% waste scenario. Distinguish measured, billed and purchased quantities; verify with professional before use. Public source evidence and exact numerical experiments are in the WP01–03 files. No approved market rate exists.
