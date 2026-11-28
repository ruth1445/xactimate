from django.db import IntegrityError, transaction
from django.db.models import Max
from .models import ProjectRevision, RevisionLine

HEADER_FIELDS = ["title", "customer", "address", "claim_number", "damage_type", "status"]
RATE_FIELDS = ["overhead_pct", "profit_pct", "tax_pct"]
TOTAL_FIELDS = ["subtotal", "overhead", "profit", "tax", "total"]

def create_revision(project, user, notes=""):
    """Copy the project's current state (via the existing calculation engine) into a new immutable revision."""
    for attempt in range(3):
        try:
            with transaction.atomic():
                lines = list(project.lines.all())
                t = project.totals()
                number = (ProjectRevision.objects.filter(project=project).aggregate(m=Max("number"))["m"] or 0) + 1
                rev = ProjectRevision.objects.create(project=project, number=number, notes=notes, created_by=user,
                    title=project.title, customer=project.customer, address=project.address,
                    claim_number=project.claim_number, damage_type=project.damage_type, project_notes=project.notes,
                    status=project.status, overhead_pct=project.overhead_pct, profit_pct=project.profit_pct,
                    tax_pct=project.tax_pct, **{k: t[k] for k in TOTAL_FIELDS})
                RevisionLine.objects.bulk_create([RevisionLine(revision=rev, position=i, area=l.area,
                    description=l.description, unit=l.unit, quantity=l.quantity, unit_price=l.unit_price,
                    amount=l.amount, source=l.source, region=l.region, price_date=l.price_date)
                    for i, l in enumerate(lines)])
                return rev
        except IntegrityError:
            if attempt == 2:
                raise

def snapshot_of_project(project):
    t = project.totals()
    d = {k: getattr(project, k) for k in HEADER_FIELDS + RATE_FIELDS}
    d.update({k: t[k] for k in TOTAL_FIELDS})
    d["lines"] = [{"area": l.area, "description": l.description, "unit": l.unit, "quantity": l.quantity,
                   "unit_price": l.unit_price, "amount": l.amount} for l in project.lines.all()]
    d["label"] = "Current estimate"
    return d

def snapshot_of_revision(rev):
    d = {k: getattr(rev, k) for k in HEADER_FIELDS + RATE_FIELDS + TOTAL_FIELDS}
    d["lines"] = [{"area": l.area, "description": l.description, "unit": l.unit, "quantity": l.quantity,
                   "unit_price": l.unit_price, "amount": l.amount} for l in rev.lines.all()]
    d["label"] = f"Revision {rev.number}"
    return d

def compare(a, b):
    """Differences from snapshot a (older/base) to b. Pure function over dicts; touches no stored data."""
    def delta(keys):
        return [{"field": k, "a": a[k], "b": b[k], "changed": a[k] != b[k]} for k in keys]
    # Lines pair up by (area, description, unit); duplicates pair in order.
    def key(l):
        return (l["area"], l["description"], l["unit"])
    pool = {}
    for l in b["lines"]:
        pool.setdefault(key(l), []).append(l)
    rows = []
    for l in a["lines"]:
        match = pool.get(key(l), [])
        if match:
            n = match.pop(0)
            status = "unchanged" if (n["quantity"], n["unit_price"]) == (l["quantity"], l["unit_price"]) else "changed"
            rows.append({"status": status, "a": l, "b": n})
        else:
            rows.append({"status": "removed", "a": l, "b": None})
    for rest in pool.values():
        rows.extend({"status": "added", "a": None, "b": n} for n in rest)
    return {"header": delta(HEADER_FIELDS), "rates": delta(RATE_FIELDS), "totals": delta(TOTAL_FIELDS), "lines": rows,
            "any_change": any(r["status"] != "unchanged" for r in rows) or any(
                x["changed"] for x in delta(HEADER_FIELDS + RATE_FIELDS + TOTAL_FIELDS))}

class RevisionReport:
    """Duck-typed stand-in for Project so the existing PDF builder renders a stored revision unchanged."""
    def __init__(self, rev):
        self._rev = rev
        self.pk = rev.project_id
        for f in ["title", "customer", "address", "claim_number", "damage_type", "status",
                  "overhead_pct", "profit_pct", "tax_pct"]:
            setattr(self, f, getattr(rev, f))
        self.notes = rev.project_notes
        self.lines = self
    def get_status_display(self):
        return dict([("draft", "Draft"), ("review", "In review"), ("complete", "Complete")]).get(self.status, self.status)
    def all(self):
        return self._rev.lines.all()
    def totals(self):
        r = self._rev
        return {k: getattr(r, k) for k in TOTAL_FIELDS}
