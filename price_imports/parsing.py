"""Strict CSV parsing and validation for price catalogue imports. Pure functions; nothing is saved here."""
import csv
import re
from decimal import Decimal
from io import StringIO
from estimates.models import UNITS

REQUIRED = ["category", "description", "unit", "source"]
OPTIONAL = ["material", "labor", "equipment", "region"]
COLUMNS = REQUIRED + OPTIONAL
COST_COLUMNS = ["material", "labor", "equipment"]
MAX_LENGTHS = {"category": 80, "description": 200, "source": 200, "region": 80}
MAX_BYTES = 1024 * 1024
MAX_ROWS = 5000
MAX_REPORTED_ERRORS = 50
UNIT_LOOKUP = {u.casefold(): u for u, _ in UNITS}
MONEY = re.compile(r"^\$?\s*(\d{1,10})(\.\d{1,2})?$")
CONTROL = re.compile(r"[\x00-\x1f\x7f]")

SAMPLE_ROWS = [
    ["Drywall", "Example only - hang and tape 1/2in drywall", "sq ft", "0.55", "1.40", "0", "Replace with your own quote", "Example region"],
    ["Painting", "Example only - two coats interior wall paint", "sq ft", "0.30", "0.85", "0", "Replace with your own quote", "Example region"],
    ["Flooring", "Example only - remove wet carpet and pad", "sq ft", "0", "0.70", "0.10", "Replace with your own quote", ""],
    ["Drying", "Example only - dehumidifier per day", "day", "0", "0", "45.00", "Replace with your own rental quote", "Example region"],
]

class CSVFileError(Exception):
    """The file as a whole cannot be read (encoding, size, header)."""

def normalise_header(name):
    return re.sub(r"[\s\-]+", "_", (name or "").strip().casefold())

def price_key(category, description, unit, region):
    """Duplicate key: same category, description, unit and region (case- and whitespace-insensitive)."""
    n = lambda v: " ".join((v or "").split()).casefold()
    return (n(category), n(description), (unit or "").casefold(), n(region))

def sample_csv():
    out = StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(["category", "description", "unit", "material", "labor", "equipment", "source", "region"])
    w.writerows(SAMPLE_ROWS)
    return out.getvalue()

def read_upload(upload):
    if upload.size > MAX_BYTES:
        raise CSVFileError(f"File is too large (limit {MAX_BYTES // 1024} KB).")
    upload.seek(0)
    raw = upload.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise CSVFileError(f"File is too large (limit {MAX_BYTES // 1024} KB).")
    if not raw.strip():
        raise CSVFileError("The file is empty.")
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise CSVFileError("The file must be UTF-8 encoded CSV. In Excel choose “CSV UTF-8 (Comma delimited)”.")

def parse_text(text):
    """Return (rows, errors). Raises CSVFileError for problems with the file or its header.

    rows: list of dicts with string values and a 1-based CSV line number in "row".
    errors: list of (row_number, message); any error means the file must not be imported.
    """
    if "\x00" in text:
        raise CSVFileError("The file contains binary data and is not a CSV.")
    try:
        records = list(csv.reader(StringIO(text, newline=""), strict=True))
    except csv.Error as exc:
        raise CSVFileError(f"The CSV could not be read: {exc}.")
    records = [(i, r) for i, r in enumerate(records, start=1) if any(c.strip() for c in r)]
    if not records:
        raise CSVFileError("The file is empty.")
    header_line, header = records[0]
    names = [normalise_header(h) for h in header]
    problems = []
    seen = set()
    for raw_name, name in zip(header, names):
        if not name:
            problems.append("A column has no heading.")
        elif name in seen:
            problems.append(f"Column “{raw_name.strip()}” appears more than once.")
        elif name not in COLUMNS:
            problems.append(f"Unknown column “{raw_name.strip()}”.")
        seen.add(name)
    missing = [c for c in REQUIRED if c not in names]
    if missing:
        problems.append("Missing required column(s): " + ", ".join(missing) + ".")
    if not any(c in names for c in COST_COLUMNS):
        problems.append("Include at least one cost column: material, labor or equipment.")
    if problems:
        raise CSVFileError(" ".join(problems) + " Expected columns: " + ", ".join(COLUMNS) + ".")
    body = records[1:]
    if not body:
        raise CSVFileError("The file has a header row but no prices.")
    if len(body) > MAX_ROWS:
        raise CSVFileError(f"Too many rows ({len(body)}); the limit is {MAX_ROWS} per file.")

    rows, errors, first_seen = [], [], {}
    for line, record in body:
        if len(record) != len(names):
            errors.append((line, f"Expected {len(names)} values but found {len(record)}."))
            continue
        values = {name: record[i].strip() for i, name in enumerate(names)}
        row = {"row": line}
        row_errors = []
        for col in REQUIRED:
            if not values.get(col):
                row_errors.append(f"{col} is required.")
        for col, limit in MAX_LENGTHS.items():
            v = values.get(col, "")
            if len(v) > limit:
                row_errors.append(f"{col} is longer than {limit} characters.")
            if CONTROL.search(v):
                row_errors.append(f"{col} contains line breaks or control characters.")
            row[col] = v
        unit = UNIT_LOOKUP.get(values.get("unit", "").casefold())
        if values.get("unit") and not unit:
            row_errors.append(f"unit “{values['unit'][:20]}” is not one of: " + ", ".join(UNIT_LOOKUP.values()) + ".")
        row["unit"] = unit or ""
        for col in COST_COLUMNS:
            v = values.get(col, "")
            if not v:
                row[col] = "0.00"
                continue
            m = MONEY.match(v)
            if not m:
                row_errors.append(f"{col} “{v[:20]}” must be a non-negative amount with at most 2 decimals (e.g. 12.50).")
                continue
            row[col] = str(Decimal(m.group(1) + (m.group(2) or "")).quantize(Decimal("0.01")))
        if not row_errors:
            key = price_key(row["category"], row["description"], row["unit"], row["region"])
            if key in first_seen:
                row_errors.append(f"Duplicate of line {first_seen[key]} in this file (same category, description, unit and region).")
            else:
                first_seen[key] = line
        errors.extend((line, e) for e in row_errors)
        if not row_errors:
            rows.append(row)
    return rows, errors
