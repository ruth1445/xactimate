"""Research-only quantity and cost worksheet. No automatic scope or market rates."""
import csv
import json
from decimal import Decimal as D, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).parent
CENT = D('.01')

def amount(x):
    v = D(str(x))
    if not v.is_finite() or v < 0:
        raise ValueError('finite nonnegative value required')
    return v

def money(x):
    return x.quantize(CENT, rounding=ROUND_HALF_UP)

def load_catalogue():
    with (ROOT/'data'/'roofing_catalogue.csv').open(newline='') as f:
        return list(csv.DictReader(f))

def gable_geometry(eave_length_ft, sloped_rafter_ft):
    """Two equal rectangular planes; rafter is already sloped, not horizontal."""
    e, r = map(amount, (eave_length_ft, sloped_rafter_ft))
    if not e or not r:
        raise ValueError('positive dimensions required')
    return {'surface_sq': 2*e*r/100, 'eave_lf': 2*e, 'rake_lf': 4*r, 'ridge_lf': e}

def estimate(job, catalogue=None):
    """All quantities and rates explicitly supplied. No missing price becomes zero."""
    rows = load_catalogue() if catalogue is None else catalogue
    q = job['quantities']; rates = job['rates']; g = job['geometry']
    if len({r['activity_id'] for r in rows}) != len(rows):
        raise ValueError('duplicate catalogue ID')
    if set(q) != {r['quantity_key'] for r in rows}:
        raise ValueError('explicit quantity for every activity required; zero means excluded')
    q = {k:amount(v) for k,v in q.items()}
    surface = amount(g['surface_sq'])
    if not surface:
        raise ValueError('positive roof surface required')
    for k in ('field_install_sq','field_remove_sq','underlay_remove_sq','underlay_install_sq','barrier_install_sq','steep_sq','high_sq'):
        if q[k] > surface:
            raise ValueError(f'{k} exceeds roof surface; only one layer modeled')
    if q['deck_replace_sf'] > surface*100:
        raise ValueError('deck area exceeds roof surface')
    if q['underlay_install_sq']+q['barrier_install_sq'] > surface and not job.get('overlap_review_note','').strip():
        raise ValueError('overlapping underlayment coverage requires explicit review note')
    edge = amount(g['eave_lf'])+amount(g['rake_lf'])
    if max(q['starter_lf'],q['drip_lf']) > edge:
        raise ValueError('edge quantity exceeds measured eaves plus rakes')
    if q['cap_lf'] > amount(g['ridge_lf'])+amount(g['hip_lf']):
        raise ValueError('cap length exceeds measured ridges plus hips')
    if q['vent_lf'] > amount(g['ridge_lf']):
        raise ValueError('vent length exceeds measured ridge')
    if max(q['steep_sq'],q['high_sq']) > q['field_install_sq']:
        raise ValueError('installation labor adjustment exceeds base installation scope')
    if q['steep_sq'] and q['high_sq'] and not job.get('surcharge_review_note','').strip():
        raise ValueError('multiple labor adjustments require nonduplication review')
    selected = {r['activity_id'] for r in rows if q[r['quantity_key']]}
    if set(rates) != selected:
        raise ValueError('rates must match exactly the selected activities')
    lines=[]
    for r in rows:
        qty=q[r['quantity_key']]
        if r['unit'] in ('EA','JOB') and qty != qty.to_integral_value():
            raise ValueError('count must be integral')
        if not qty:
            continue
        a=rates[r['activity_id']]
        if set(a) != {'material','labor','equipment','source'} or not str(a['source']).strip():
            raise ValueError('complete cost components and source required')
        parts={k:money(qty*amount(a[k])) for k in ('material','labor','equipment')}
        lines.append({'activity_id':r['activity_id'],'description':r['description'],'unit':r['unit'],'quantity':qty,'unit_rate':sum(amount(a[k]) for k in parts),'source':a['source'],**parts,'total':sum(parts.values())})
    material=sum((l['material'] for l in lines),D(0)); direct=sum((l['total'] for l in lines),D(0))
    # Explicit demonstration policy, not jurisdiction or insurer rules.
    tax_pct, op, pp=map(amount,(job['material_tax_pct'],job['overhead_pct'],job['profit_pct']))
    if max(tax_pct,op,pp)>100:
        raise ValueError('percentage exceeds 100')
    tax=money(material*tax_pct/100)
    if job['markup_base'] not in ('direct','direct_plus_material_tax'):
        raise ValueError('explicit supported markup base required')
    base=direct+tax if job['markup_base']=='direct_plus_material_tax' else direct
    overhead=money(base*op/100); profit=money(base*pp/100)
    return {'status':'RESEARCH ONLY - NOT APPROVED FOR BILLING','lines':lines,'material_subtotal':material,'direct_subtotal':direct,'material_tax':tax,'markup_base_amount':base,'overhead':overhead,'profit':profit,'total':direct+tax+overhead+profit}

def render_report(result):
    out=['# Illustrative roofing estimate','',result['status'],'','| ID | Activity | Qty | Unit | Unit rate | Amount |','|---|---|---:|---|---:|---:|']
    for l in result['lines']:
        out.append(f"| {l['activity_id']} | {l['description']} | {l['quantity']} | {l['unit']} | ${l['unit_rate']:.2f} | ${l['total']:.2f} |")
    for k in ('material_subtotal','direct_subtotal','material_tax','markup_base_amount','overhead','profit','total'):
        out.append(f"\n- {k.replace('_',' ').capitalize()}: ${result[k]:,.2f}")
    out.append('\nAll rates are fictional demonstration inputs, not actual Maryland rates. Tax and markup policy is illustrative only. Scope, quantities, prices and applicability require professional review.')
    return '\n'.join(out)+'\n'

if __name__=='__main__':
    job=json.loads((ROOT/'sample_roof_job.json').read_text())
    result=estimate(job)
    (ROOT/'sample_roof_results.json').write_text(json.dumps(result,default=str,indent=2)+'\n')
    (ROOT/'SAMPLE_ESTIMATE.md').write_text(render_report(result))
    print(render_report(result))
