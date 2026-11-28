from decimal import Decimal
from django.conf import settings
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from .calculations import line_total, totals

UNITS = [(v, v) for v in ("sq ft", "lin ft", "cu ft", "each", "hour", "day", "job")]
NONNEG = MinValueValidator(Decimal("0"))
PERCENT = [NONNEG, MaxValueValidator(Decimal("100"))]

class Project(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    customer = models.CharField(max_length=120, blank=True)
    address = models.CharField(max_length=250, blank=True)
    claim_number = models.CharField(max_length=80, blank=True)
    damage_type = models.CharField(max_length=80, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=15, choices=[("draft", "Draft"), ("review", "In review"), ("complete", "Complete")], default="draft")
    overhead_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=PERCENT)
    profit_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=PERCENT)
    tax_pct = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=PERCENT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at", "-pk"]

    def __str__(self):
        return self.title

    def totals(self):
        return totals(((i.quantity, i.unit_price) for i in self.lines.all()), self.overhead_pct, self.profit_pct, self.tax_pct)

class PriceItem(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    category = models.CharField(max_length=80)
    description = models.CharField(max_length=200)
    unit = models.CharField(max_length=12, choices=UNITS)
    material = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[NONNEG])
    labor = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[NONNEG])
    equipment = models.DecimalField(max_digits=12, decimal_places=2, default=0, validators=[NONNEG])
    source = models.CharField(max_length=200, help_text="Your own quote, supplier, or licensed source.")
    region = models.CharField(max_length=80, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["category", "description", "pk"]

    @property
    def unit_price(self):
        return self.material + self.labor + self.equipment

    def __str__(self):
        return f"{self.description} ({self.unit}, ${self.unit_price})"

class EstimateLine(models.Model):
    project = models.ForeignKey(Project, related_name="lines", on_delete=models.CASCADE)
    area = models.CharField(max_length=80, blank=True)
    description = models.CharField(max_length=200)
    unit = models.CharField(max_length=12, choices=UNITS)
    quantity = models.DecimalField(max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))])
    unit_price = models.DecimalField(max_digits=13, decimal_places=2, validators=[NONNEG])
    source = models.CharField(max_length=200, blank=True)
    region = models.CharField(max_length=80, blank=True)
    price_date = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["pk"]

    @property
    def amount(self):
        return line_total(self.quantity, self.unit_price)
