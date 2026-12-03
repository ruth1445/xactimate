"""Research-only roofing quantities. No prices or coverage decisions are inferred."""
from decimal import Decimal, ROUND_CEILING

def d(value):
    x = Decimal(str(value))
    if not x.is_finite():
        raise ValueError('finite input required')
    return x

def positive(value):
    x = d(value)
    if x <= 0: raise ValueError('positive input required')
    return x

def nonnegative(value):
    x = d(value)
    if x < 0: raise ValueError('nonnegative input required')
    return x

def squares(surface_sqft):
    return nonnegative(surface_sqft) / 100

def sloped_area(horizontal_sqft, rise_per_12):
    """For a plane with uniform pitch; horizontal projection, not sloped area."""
    return nonnegative(horizontal_sqft) * (1 + (nonnegative(rise_per_12)/12)**2).sqrt()

def purchase_bundles(surface_sqft, waste_fraction, coverage_sqft_per_group, bundles_per_group):
    """Average coverage per bundle; verify actual packaging mix and supplier quantities."""
    area = nonnegative(surface_sqft) * (1 + nonnegative(waste_fraction))
    coverage = positive(coverage_sqft_per_group)
    count = positive(bundles_per_group)
    if count != count.to_integral_value(): raise ValueError('bundle count must be integral')
    return int((area*count/coverage).to_integral_value(rounding=ROUND_CEILING))

def labor_hours(work_sq, effective_yield):
    return nonnegative(work_sq)/positive(effective_yield)

def effective_yield(direct_yield, supporting_fraction):
    s=nonnegative(supporting_fraction)
    if s >= 1: raise ValueError('supporting fraction must be below 1')
    return positive(direct_yield)*(1-s)

def resource_cost(material_per_sq, equipment_per_sq, rlr_per_hour, effective_sq_per_hour):
    """All inputs required; no automatic zero substitution. No market premiums or taxes."""
    return nonnegative(material_per_sq)+nonnegative(equipment_per_sq)+nonnegative(rlr_per_hour)/positive(effective_sq_per_hour)

if __name__ == '__main__':
    print('Reference roof, measured SQ:', squares(2000))
    print('Nominal bundle estimate:', purchase_bundles(2000,'.10',100,3))
    print('Inspected coverage bundle estimate:', purchase_bundles(2000,'.10','98.4',3))
