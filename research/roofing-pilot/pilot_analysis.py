"""Descriptive acquisition audit and deterministic scenarios, not a pricing estimator."""
from pathlib import Path
from decimal import Decimal as D, ROUND_HALF_UP
from measurements import purchase_bundles, squares
import csv, json
ROOT=Path(__file__).parent

def read(name):
    with (ROOT/'data'/name).open(newline='') as f: return list(csv.DictReader(f))
def money(x): return D(x).quantize(D('.01'),rounding=ROUND_HALF_UP)
def main():
    prices={r['observation_id']:r for r in read('resource_prices.csv')}
    spec=json.loads((ROOT/'reference_job.json').read_text())
    q=squares(spec['surface_sqft'])
    b=purchase_bundles(spec['surface_sqft'],spec['waste_fraction_scenario'],'98.4',3)
    assert b>=39
    out=[]
    for key in ['RP02','RP01','RP03']:
        p=D(prices[key]['price_usd']); total=b*p
        out.append({'observation_id':key,'bundles':b,'shingle_expenditure_usd':str(money(total)),'per_measured_sq_usd':str(money(total/q)),'status':'unlocalized scenario; not installed price'})
    # One box can suffice under provisional nominal fastener count; unused stock is not necessarily consumed.
    nails=D('256')*q*(1+D(str(spec['waste_fraction_scenario'])))
    box=D(prices['RP04']['price_usd'])
    assert nails<=7200
    tool_total=sum(D(prices[k]['price_usd']) for k in ['RP06','RP07'])
    result={'shingle_scenarios':out,'illustrative_nail_purchase':{'nominal_nails_with_allowance':str(nails),'box_price_usd':str(box),'allocated_consumed_cost_usd':str(money(nails/7200*box)),'warning':'nominal nail allowance not verified; purchase and allocated use differ'},'equipment_scenario':{'one_nailer_plus_one_compressor_8h_usd':str(tool_total),'per_measured_sq_usd':str(money(tool_total/q)),'warning':'not a verified equipment assembly'},'counts':{'resource_price_rows':len(prices),'local_supplier_price_rows':sum(r['verification_status']=='advertised_local_supplier' for r in prices.values()),'local_shingle_price_rows':sum(bool(r['county']) and r['resource']=='field shingles' for r in prices.values()),'eligible_quotes':len(read('market_quotes.csv')),'excluded_context_ranges':len(read('market_context.csv')),'field_productivity_rows':len(read('productivity_log.csv'))},'installed_price':None,'reason':'No eligible installed quotes or verified RLR and effective yield.'}
    print(json.dumps(result,indent=2));(ROOT/'pilot_results.json').write_text(json.dumps(result,indent=2)+'\n')
    return result
if __name__=='__main__': main()
