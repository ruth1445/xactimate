from datetime import timedelta
from django.conf import settings
from django.db import models
from django.utils import timezone
from estimates.models import PriceItem

PENDING_LIFETIME = timedelta(hours=24)

class PriceImport(models.Model):
    """One uploaded CSV. Validated rows wait here (pending) until the owner confirms or cancels."""
    PENDING, COMPLETED, CANCELLED = "pending", "completed", "cancelled"
    STATUSES = [(PENDING, "Awaiting confirmation"), (COMPLETED, "Imported"), (CANCELLED, "Cancelled")]
    SKIP, UPDATE, CREATE = "skip", "update", "create"
    DUPLICATE_MODES = [
        (SKIP, "Skip duplicates — keep my existing prices unchanged"),
        (UPDATE, "Update matching prices with the file's costs and source"),
        (CREATE, "Add duplicates as separate new prices (keep both)"),
    ]

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="price_imports")
    filename = models.CharField(max_length=120)
    status = models.CharField(max_length=10, choices=STATUSES, default=PENDING)
    rows = models.JSONField(default=list, blank=True, help_text="Validated rows; cleared once imported or cancelled.")
    row_count = models.PositiveIntegerField(default=0)
    duplicate_mode = models.CharField(max_length=10, choices=DUPLICATE_MODES, blank=True)
    created_count = models.PositiveIntegerField(default=0)
    updated_count = models.PositiveIntegerField(default=0)
    skipped_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return f"{self.filename} ({self.get_status_display()})"

    @property
    def expired(self):
        return self.status == self.PENDING and self.created_at < timezone.now() - PENDING_LIFETIME

class ImportedPrice(models.Model):
    """Audit trail: which price each import created or updated, with the values it replaced."""
    CREATED, UPDATED = "created", "updated"
    price_import = models.ForeignKey(PriceImport, on_delete=models.CASCADE, related_name="records")
    price_item = models.ForeignKey(PriceItem, null=True, on_delete=models.SET_NULL, related_name="import_records")
    row_number = models.PositiveIntegerField()
    action = models.CharField(max_length=10, choices=[(CREATED, "Created"), (UPDATED, "Updated")])
    previous = models.JSONField(null=True, blank=True, help_text="Values before an update.")

    class Meta:
        ordering = ["row_number"]
