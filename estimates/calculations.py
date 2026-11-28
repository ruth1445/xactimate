from decimal import Decimal, ROUND_HALF_UP

CENT = Decimal("0.01")
HUNDRED = Decimal("100")

def money(value):
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)

def line_total(quantity, unit_price):
    return money(quantity * unit_price)

def totals(lines, overhead_pct, profit_pct, tax_pct):
    """All percentages apply to direct costs independently; not insurer-specific."""
    subtotal = money(sum((line_total(q, p) for q, p in lines), Decimal("0")))
    overhead = money(subtotal * overhead_pct / HUNDRED)
    profit = money(subtotal * profit_pct / HUNDRED)
    tax = money(subtotal * tax_pct / HUNDRED)
    return {"subtotal": subtotal, "overhead": overhead, "profit": profit,
            "tax": tax, "total": subtotal + overhead + profit + tax}
