"""CSV export of a report's line items and totals, hardened against spreadsheet formula injection."""
import csv
from decimal import Decimal
from io import StringIO
from django.utils import timezone

# Leading characters that make Excel / LibreOffice / Sheets evaluate a cell (OWASP CSV injection guidance),
# plus their full-width forms which some spreadsheet apps normalise.
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r", "\n", "＝", "＋", "－", "＠")

HEADER = ["Record type", "Line", "Room", "Repair category", "Description", "Unit", "Quantity", "Unit price",
          "Amount", "Price source", "Region", "Price date"]

def safe_cell(value):
    """Neutralise text that a spreadsheet could interpret as a formula. Numbers are emitted unchanged."""
    if value is None:
        return ""
    if isinstance(value, (Decimal, int)):
        return str(value)
    text = str(value)
    if text.startswith(FORMULA_PREFIXES) or text.lstrip().startswith(FORMULA_PREFIXES):
        return "'" + text
    return text

def _row(*cells):
    return [safe_cell(c) for c in cells]

def export_csv(report):
    out = StringIO()
    out.write("﻿")  # UTF-8 BOM so spreadsheet apps detect the encoding
    w = csv.writer(out, quoting=csv.QUOTE_MINIMAL, lineterminator="\r\n")
    w.writerow(HEADER)
    w.writerow(_row("estimate", "", "", "", f"Estimate #{report.estimate_number}: {report.title} ({report.version_label})",
                    "", "", "", "", "", "", ""))
    for l in report.lines:
        date = timezone.localtime(l.price_date).date().isoformat() if l.price_date else ""
        w.writerow(_row("item", l.number, l.area, l.category, l.description, l.unit, l.quantity, l.unit_price, l.amount,
                        l.source, l.region, date))
    t = report.totals
    for label, key in [("Direct costs", "subtotal"), (f"Overhead ({report.overhead_pct}%)", "overhead"),
                       (f"Profit ({report.profit_pct}%)", "profit"), (f"Tax ({report.tax_pct}%)", "tax"),
                       ("Estimated total", "total")]:
        w.writerow(_row("total", "", "", "", label, "", "", "", t[key], "", "", ""))
    return out.getvalue()
