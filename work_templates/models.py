from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator
from decimal import Decimal
from estimates.models import UNITS, NONNEG
from estimates.calculations import line_total

class WorkTemplate(models.Model):
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=120)
    description = models.CharField(max_length=250, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name", "pk"]

    def __str__(self):
        return self.name

class TemplateLine(models.Model):
    template = models.ForeignKey(WorkTemplate, related_name="lines", on_delete=models.CASCADE)
    area = models.CharField(max_length=80, blank=True)
    description = models.CharField(max_length=200)
    unit = models.CharField(max_length=12, choices=UNITS)
    quantity = models.DecimalField(max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))])
    unit_price = models.DecimalField(max_digits=13, decimal_places=2, validators=[NONNEG])
    source = models.CharField(max_length=200, blank=True)
    region = models.CharField(max_length=80, blank=True)
    price_date = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["pk"]

    @property
    def amount(self):
        return line_total(self.quantity, self.unit_price)
