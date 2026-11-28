"""Planning and applying a confirmed import. All writes for one import happen in a single transaction."""
from dataclasses import dataclass, field
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from estimates.models import PriceItem
from .models import ImportedPrice, PriceImport
from .parsing import price_key

class ImportBlocked(Exception):
    """The import cannot proceed as requested; nothing was written."""

@dataclass
class RowPlan:
    row: dict
    matches: list = field(default_factory=list)

    @property
    def is_duplicate(self):
        return bool(self.matches)

    @property
    def unit_price(self):
        return sum((Decimal(self.row[c]) for c in ("material", "labor", "equipment")), Decimal("0"))

    def action(self, mode):
        if not self.matches or mode == PriceImport.CREATE:
            return "create"
        if mode == PriceImport.SKIP:
            return "skip"
        if mode == PriceImport.UPDATE:
            return "update" if len(self.matches) == 1 else "ambiguous"
        return "choose"

def plan_rows(owner, rows):
    index = {}
    for item in PriceItem.objects.filter(owner=owner).order_by("pk"):
        index.setdefault(price_key(item.category, item.description, item.unit, item.region), []).append(item)
    return [RowPlan(r, index.get(price_key(r["category"], r["description"], r["unit"], r["region"]), [])) for r in rows]

def apply_import(price_import, mode):
    """Apply a pending import with the chosen duplicate mode. Raises ImportBlocked; rolls back on any error."""
    with transaction.atomic():
        # Claim the import atomically so a double submit cannot apply it twice.
        claimed = PriceImport.objects.filter(pk=price_import.pk, owner=price_import.owner,
                                             status=PriceImport.PENDING).update(status=PriceImport.COMPLETED)
        if not claimed:
            raise ImportBlocked("This import has already been processed or cancelled.")
        if price_import.expired:
            raise ImportBlocked("This preview has expired. Upload the file again.")
        plans = plan_rows(price_import.owner, price_import.rows)
        if any(p.is_duplicate for p in plans) and mode not in dict(PriceImport.DUPLICATE_MODES):
            raise ImportBlocked("Some rows match existing prices. Choose how duplicates should be handled.")
        if mode == PriceImport.UPDATE and any(p.action(mode) == "ambiguous" for p in plans):
            raise ImportBlocked("Some rows match more than one existing price, so an update would be ambiguous. "
                                "Choose skip or add as new, or tidy the price library first.")
        created = updated = skipped = 0
        records = []
        for p in plans:
            r, act = p.row, p.action(mode)
            if act == "skip":
                skipped += 1
                continue
            if act == "create":
                item = PriceItem(owner=price_import.owner, category=r["category"], description=r["description"],
                    unit=r["unit"], material=Decimal(r["material"]), labor=Decimal(r["labor"]),
                    equipment=Decimal(r["equipment"]), source=r["source"], region=r["region"])
                previous, created = None, created + 1
            else:
                item = p.matches[0]
                previous = {f: str(getattr(item, f)) for f in ("material", "labor", "equipment", "source")}
                previous["updated_at"] = item.updated_at.isoformat()
                item.material, item.labor, item.equipment = Decimal(r["material"]), Decimal(r["labor"]), Decimal(r["equipment"])
                item.source = r["source"]
                updated += 1
            try:
                item.full_clean()
            except ValidationError as exc:
                raise ImportBlocked(f"Row {r['row']}: {'; '.join(exc.messages)}")
            item.save()
            records.append(ImportedPrice(price_import=price_import, price_item=item, row_number=r["row"],
                action=ImportedPrice.CREATED if act == "create" else ImportedPrice.UPDATED, previous=previous))
        ImportedPrice.objects.bulk_create(records)
        PriceImport.objects.filter(pk=price_import.pk).update(duplicate_mode=mode or "", created_count=created,
            updated_count=updated, skipped_count=skipped, rows=[], completed_at=timezone.now())
    price_import.refresh_from_db()
    return price_import
