"""Research-only cost allocation and calibration. No default market rate."""
from decimal import Decimal as D, ROUND_HALF_UP
import json
from pathlib import Path


def nonnegative(x):
    v = D(str(x))
    if not v.is_finite() or v < 0:
        raise ValueError('finite nonnegative input required')
    return v


def positive(x):
    v = nonnegative(x)
    if not v:
        raise ValueError('positive input required')
    return v


def payroll_scenario_2026(gross_wages, md_ui_rate, futa_net_rate):
    """One employee, full-year, all wages assumed covered by each tax.
    Rates supplied explicitly; simplified illustration, not payroll compliance code.
    """
    w, md, fu = map(nonnegative, (gross_wages, md_ui_rate, futa_net_rate))
    if not D('.003') <= md <= D('.075') or not D('.006') <= fu <= D('.06'):
        raise ValueError('outside modeled 2026 contributory rate range')
    return {'social_security': min(w, D(184500))*D('.062'),
            'medicare': w*D('.0145'), 'futa': min(w,D(7000))*fu,
            'md_ui': min(w,D(8500))*md}


def allocated_labor_rate(wages, payroll_taxes, workers_comp, other_benefits,
                         labor_overhead, attributable_hours):
    """Non-overlapping cost pools / all attributable activity person-hours.
    Wages include paid non-attributable time; hours include attributable support.
    Other benefits must exclude paid wages and separately counted taxes/insurance.
    General O&P and separately priced equipment excluded.
    """
    costs = [nonnegative(x) for x in (wages,payroll_taxes,workers_comp,other_benefits,labor_overhead)]
    return sum(costs)/positive(attributable_hours)


def pooled_yield(records):
    """Records already verified as comparable and nonoverlapping; (SQ,direct,support)."""
    records = [(positive(q),positive(d),nonnegative(s)) for q,d,s in records]
    if not records:
        raise ValueError('no activity observations')
    q = sum(r[0] for r in records)
    hours = sum(r[1]+r[2] for r in records)
    return q/hours


def fit_shared_rate(records):
    """Same accounting basis and labor pool; (attributable hours, allocated labor cost).
    Returns exposure-weighted rate and through-origin OLS; not population inference.
    """
    rows = [(positive(h),nonnegative(c)) for h,c in records]
    if not rows:
        raise ValueError('no labor observations')
    return {'ratio': sum(c for h,c in rows)/sum(h for h,c in rows),
            'ols_origin': sum(h*c for h,c in rows)/sum(h*h for h,c in rows)}


def money(v):
    return str(v.quantize(D('.01'),rounding=ROUND_HALF_UP))


def experiment():
    # All values except the inherited wage benchmark and statutory rates are synthetic.
    w = D('28.05')*2000
    taxes = payroll_scenario_2026(w,'.02','.006')
    subtotal = w+sum(taxes.values())
    rates = {str(h): money(allocated_labor_rate(w,sum(taxes.values()),4500,6000,6000,h))
             for h in (1200,1600,1800)}
    fit = fit_shared_rate([(20,1200),(30,1650),(50,3250)])
    return {'status':'synthetic demonstration; not a calibrated local RLR or installed price',
            'annual_wages':money(w),'payroll_taxes':{k:money(v) for k,v in taxes.items()},
            'wage_plus_tax_subtotal':money(subtotal),'assumed_workers_comp':4500,
            'assumed_other_benefits':6000,'assumed_labor_overhead':6000,
            'allocated_rate_by_attributable_hours':rates,
            'pooled_yield_example':str(pooled_yield([(20,30,10),(10,8,2)])),
            'unweighted_job_yield_example':'0.75',
            'shared_rate_fit_example':{k:money(v) for k,v in fit.items()},
            'calibrated_local_rate':None,'calibrated_local_yield':None}


if __name__ == '__main__':
    result = json.dumps(experiment(),indent=2)+'\n'
    Path(__file__).with_name('labor_results.json').write_text(result)
    print(result,end='')
