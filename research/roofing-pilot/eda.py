"""WP03: acquisition audit and sensitivity analysis. Not an installed-price estimator."""
from pathlib import Path
from decimal import Decimal as D, ROUND_HALF_UP
import csv, json
from measurements import purchase_bundles, squares, resource_cost
ROOT=Path(__file__).parent

def read(name):
    with (ROOT/'data'/name).open(newline='') as f: return list(csv.DictReader(f))
def money(v): return str(D(v).quantize(D('.01'),rounding=ROUND_HALF_UP))
def analyze():
    spec=json.loads((ROOT/'reference_job.json').read_text())
    q=squares(spec['surface_sqft'])
    bundles=purchase_bundles(spec['surface_sqft'],spec['waste_fraction_scenario'],'98.4',3)
    rows=read('resource_prices.csv'); prices={r['observation_id']:D(r['price_usd']) for r in rows}
    assert len(prices)==len(rows) and bundles>=39
    assert all(r['source_ref'] in {s['source_id'] for s in read('sources.csv')} for r in rows)
    nails=D('256')*q*(1+D(str(spec['waste_fraction_scenario'])))
    nails_per_sq=nails/7200*prices['RP04']/q
    equipment=(prices['RP06']+prices['RP07'])/q
    base=bundles*prices['RP02']/q+nails_per_sq+equipment
    rates=[D(40),D(60),D(80)]; yields=[D('.5'),D(1),D(2)]
    sensitivity=[{'assumed_rlr_usd_hr':str(r),'assumed_effective_yield_sq_person_hr':str(y),'labor_usd_sq':money(r/y),'modeled_components_usd_sq':money(resource_cost(base-equipment,equipment,r,y))} for r in rates for y in yields]
    benefit_ratio=D('15.84')/D('36.13')
    quotes=read('market_quotes.csv'); logs=read('productivity_log.csv')
    result={'reference_measured_sq':str(q),'bundle_count':bundles,'resource_rows':len(rows),'distinct_resource_providers':len({r['provider_id'] for r in rows}),'shingle_price_rows':3,'shingle_providers':2,'localized_equipment_rows':2,'localized_shingle_rows':0,'context_ranges_excluded':len(read('market_context.csv')),'quote_rows':len(quotes),'field_productivity_rows':len(logs),'regular_shingle_spread_usd_bundle':money(prices['RP03']-prices['RP01']),'bulk_savings_usd_reference_job':money(bundles*(prices['RP01']-prices['RP02'])),'regular_shingle_spread_usd_reference_job':money(bundles*(prices['RP03']-prices['RP01'])),'bulk_partial_resource_cost_usd_sq':money(base),'benefit_proxy_ratio':str(benefit_ratio.quantize(D('.0001'))),'metro_median_plus_proxy_benefits_usd_hr':money(D('28.05')*(1+benefit_ratio)),'pg_public_works_wage_fringe_usd_hr':money(D('33.56')+D('14.71')),'sensitivity':sensitivity,'market_estimate':None,'reason':'No scope-matched independent installed-price quotes; no local verified RLR or yield. No population inference, clustering, CI or trained model.'}
    return result
if __name__=='__main__':
    r=analyze(); (ROOT/'eda_results.json').write_text(json.dumps(r,indent=2)+'\n'); print(json.dumps(r,indent=2))
