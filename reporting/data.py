"""Read-only report model built from a live project or a stored revision.

Nothing here recalculates prices: line amounts come from ``EstimateLine.amount`` (current estimate) or the amount
stored on ``RevisionLine`` (historical revision), and grand totals come from ``Project.totals()`` or the totals
stored on the revision. Group subtotals are sums of those already-rounded line amounts, which is the same rule the
existing calculation engine uses for direct costs.
"""
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from django.utils import timezone
from estimates.calculations import money
from estimates.models import PriceItem, Project

STATUS_LABELS = dict(Project._meta.get_field("status").choices)
NO_ROOM = "General / unassigned"
NO_CATEGORY = "Other / custom items"
GROUPINGS = [
    ("room_category", "Room, then repair category"),
    ("room", "Room only"),
    ("category", "Repair category only"),
    ("none", "Single list (no grouping)"),
]

def _norm(value):
    return " ".join((value or "").split()).casefold()

@dataclass
class ReportLine:
    number: int
    area: str
    category: str
    description: str
    unit: str
    quantity: Decimal
    unit_price: Decimal
    amount: Decimal
    source: str = ""
    region: str = ""
    price_date: datetime | None = None

    @property
    def room(self):
        return self.area.strip() or NO_ROOM

    @property
    def category_label(self):
        return self.category or NO_CATEGORY

@dataclass
class Group:
    name: str
    lines: list = field(default_factory=list)
    subgroups: list = field(default_factory=list)

    @property
    def subtotal(self):
        return money(sum((l.amount for l in self.lines), Decimal("0")))

@dataclass
class EstimateReport:
    project: Project
    revision_number: int | None
    revision_saved_at: datetime | None
    title: str
    customer: str
    address: str
    claim_number: str
    damage_type: str
    status: str
    notes: str
    overhead_pct: Decimal
    profit_pct: Decimal
    tax_pct: Decimal
    totals: dict
    lines: list
    generated_at: datetime = field(default_factory=timezone.now)

    @property
    def estimate_number(self):
        return self.project.pk

    @property
    def status_display(self):
        return STATUS_LABELS.get(self.status, self.status)

    @property
    def version_label(self):
        return f"Revision {self.revision_number}" if self.revision_number else "Current estimate"

    @property
    def has_rooms(self):
        return any(l.area.strip() for l in self.lines)

    @property
    def has_categories(self):
        return any(l.category for l in self.lines)

def catalogue_categories(owner_id):
    """Map (description, unit, source, region) -> category for the owner's price library.

    Estimate lines do not store a category, so a line is labelled only when it matches exactly one category in the
    library. This is a display label; it never changes a price.
    """
    index = {}
    for item in PriceItem.objects.filter(owner_id=owner_id).only("category", "description", "unit", "source", "region"):
        key = (_norm(item.description), item.unit, _norm(item.source), _norm(item.region))
        index.setdefault(key, set()).add(item.category.strip())
    return {k: next(iter(v)) for k, v in index.items() if len(v) == 1}

def _lines(rows, categories):
    out = []
    for i, l in enumerate(rows, start=1):
        key = (_norm(l.description), l.unit, _norm(l.source), _norm(l.region))
        out.append(ReportLine(number=i, area=l.area or "", category=categories.get(key, ""), description=l.description,
            unit=l.unit, quantity=l.quantity, unit_price=l.unit_price, amount=l.amount, source=l.source or "",
            region=l.region or "", price_date=l.price_date))
    return out

def from_project(project):
    return EstimateReport(project=project, revision_number=None, revision_saved_at=None, title=project.title,
        customer=project.customer, address=project.address, claim_number=project.claim_number,
        damage_type=project.damage_type, status=project.status, notes=project.notes,
        overhead_pct=project.overhead_pct, profit_pct=project.profit_pct, tax_pct=project.tax_pct,
        totals=project.totals(), lines=_lines(project.lines.all(), catalogue_categories(project.owner_id)))

def from_revision(revision):
    """Uses the revision's stored prices, amounts and totals so historical figures are preserved exactly."""
    project = revision.project
    return EstimateReport(project=project, revision_number=revision.number, revision_saved_at=revision.created_at,
        title=revision.title, customer=revision.customer, address=revision.address,
        claim_number=revision.claim_number, damage_type=revision.damage_type, status=revision.status,
        notes=revision.project_notes, overhead_pct=revision.overhead_pct, profit_pct=revision.profit_pct,
        tax_pct=revision.tax_pct,
        totals={k: getattr(revision, k) for k in ("subtotal", "overhead", "profit", "tax", "total")},
        lines=_lines(revision.lines.all(), catalogue_categories(project.owner_id)))

def _bucket(lines, key, label):
    groups = {}
    for line in lines:
        k = _norm(key(line))
        if k not in groups:
            groups[k] = Group(name=label(line))
        groups[k].lines.append(line)
    return list(groups.values())

def group_lines(report, mode):
    """Return (effective_mode, groups). Category grouping falls back when no line has a known category."""
    lines = report.lines
    if mode in ("room_category", "category") and not report.has_categories:
        mode = "room" if mode == "room_category" else "none"
    if mode in ("room_category", "room") and not report.has_rooms:
        mode = "category" if mode == "room_category" and report.has_categories else "none"
    if mode == "none":
        return mode, [Group(name="All items", lines=list(lines))]
    if mode == "category":
        return mode, _bucket(lines, lambda l: l.category, lambda l: l.category_label)
    rooms = _bucket(lines, lambda l: l.area, lambda l: l.room)
    if mode == "room_category":
        for room in rooms:
            room.subgroups = _bucket(room.lines, lambda l: l.category, lambda l: l.category_label)
    return mode, rooms
