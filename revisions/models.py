from django.conf import settings
from django.db import models
from estimates.models import Project, UNITS

class ImmutableError(Exception):
    pass

class ImmutableQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ImmutableError("Revision snapshots cannot be modified.")
    def bulk_update(self, *a, **k):
        raise ImmutableError("Revision snapshots cannot be modified.")
    def delete(self):
        raise ImmutableError("Revision snapshots cannot be deleted individually.")

class ImmutableModel(models.Model):
    objects = ImmutableQuerySet.as_manager()

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ImmutableError("Revision snapshots cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableError("Revision snapshots cannot be deleted individually.")

class ProjectRevision(ImmutableModel):
    """Frozen copy of a project's details, line items, rates and totals. Deleted only with its project."""
    project = models.ForeignKey(Project, related_name="revisions", on_delete=models.CASCADE)
    number = models.PositiveIntegerField()
    notes = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    title = models.CharField(max_length=120)
    customer = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=250, blank=True)
    claim_number = models.CharField(max_length=80, blank=True)
    damage_type = models.CharField(max_length=80, blank=True)
    project_notes = models.TextField(blank=True)
    status = models.CharField(max_length=15)
    overhead_pct = models.DecimalField(max_digits=5, decimal_places=2)
    profit_pct = models.DecimalField(max_digits=5, decimal_places=2)
    tax_pct = models.DecimalField(max_digits=5, decimal_places=2)
    subtotal = models.DecimalField(max_digits=16, decimal_places=2)
    overhead = models.DecimalField(max_digits=16, decimal_places=2)
    profit = models.DecimalField(max_digits=16, decimal_places=2)
    tax = models.DecimalField(max_digits=16, decimal_places=2)
    total = models.DecimalField(max_digits=16, decimal_places=2)

    class Meta:
        ordering = ["-number"]
        constraints = [models.UniqueConstraint(fields=["project", "number"], name="unique_revision_number")]

    def __str__(self):
        return f"{self.project_id} rev {self.number}"

class RevisionLine(ImmutableModel):
    revision = models.ForeignKey(ProjectRevision, related_name="lines", on_delete=models.CASCADE)
    position = models.PositiveIntegerField()
    area = models.CharField(max_length=80, blank=True)
    description = models.CharField(max_length=200)
    unit = models.CharField(max_length=12, choices=UNITS)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit_price = models.DecimalField(max_digits=13, decimal_places=2)
    amount = models.DecimalField(max_digits=16, decimal_places=2)
    source = models.CharField(max_length=200, blank=True)
    region = models.CharField(max_length=80, blank=True)
    price_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["position"]
