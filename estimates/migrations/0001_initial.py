import decimal
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

def moneyfield(digits=12):
    return models.DecimalField(decimal_places=2, max_digits=digits, default=0, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0"))])

def percent():
    return models.DecimalField(decimal_places=2, max_digits=5, default=0, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0")), django.core.validators.MaxValueValidator(decimal.Decimal("100"))])

def unit():
    return models.CharField(max_length=12, choices=[(v,v) for v in ("sq ft","lin ft","cu ft","each","hour","day","job")])

def ident():
    return models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")

def owner():
    return models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="Project", fields=[
            ("id", ident()), ("title", models.CharField(max_length=120)), ("customer", models.CharField(max_length=120, blank=True)),
            ("address", models.CharField(max_length=250, blank=True)), ("claim_number", models.CharField(max_length=80, blank=True)),
            ("damage_type", models.CharField(max_length=80, blank=True)), ("notes", models.TextField(blank=True)),
            ("status", models.CharField(max_length=15, choices=[("draft","Draft"),("review","In review"),("complete","Complete")], default="draft")),
            ("overhead_pct", percent()), ("profit_pct", percent()), ("tax_pct", percent()),
            ("created_at", models.DateTimeField(auto_now_add=True)), ("updated_at", models.DateTimeField(auto_now=True)), ("owner", owner()),
        ], options={"ordering": ["-updated_at", "-pk"]}),
        migrations.CreateModel(name="PriceItem", fields=[
            ("id", ident()), ("category", models.CharField(max_length=80)), ("description", models.CharField(max_length=200)), ("unit", unit()),
            ("material", moneyfield()), ("labor", moneyfield()), ("equipment", moneyfield()),
            ("source", models.CharField(max_length=200, help_text="Your own quote, supplier, or licensed source.")),
            ("region", models.CharField(max_length=80, blank=True)), ("updated_at", models.DateTimeField(auto_now=True)), ("owner", owner()),
        ], options={"ordering": ["category","description","pk"]}),
        migrations.CreateModel(name="EstimateLine", fields=[
            ("id", ident()), ("area", models.CharField(max_length=80, blank=True)), ("description", models.CharField(max_length=200)), ("unit", unit()),
            ("quantity", models.DecimalField(max_digits=12, decimal_places=3, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0.001"))])),
            ("unit_price", models.DecimalField(max_digits=13, decimal_places=2, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0"))])),
            ("source", models.CharField(max_length=200, blank=True)), ("region", models.CharField(max_length=80, blank=True)),
            ("price_date", models.DateTimeField(null=True, blank=True)), ("created_at", models.DateTimeField(auto_now_add=True)),
            ("project", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lines", to="estimates.project")),
        ], options={"ordering": ["pk"]}),
    ]
