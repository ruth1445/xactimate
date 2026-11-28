import decimal
import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

class Migration(migrations.Migration):
    initial = True
    dependencies = [migrations.swappable_dependency(settings.AUTH_USER_MODEL)]
    operations = [
        migrations.CreateModel(name="WorkTemplate", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("name", models.CharField(max_length=120)),
            ("description", models.CharField(blank=True, max_length=250)),
            ("updated_at", models.DateTimeField(auto_now=True)),
            ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to=settings.AUTH_USER_MODEL)),
        ], options={"ordering": ["name", "pk"]}),
        migrations.CreateModel(name="TemplateLine", fields=[
            ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
            ("area", models.CharField(blank=True, max_length=80)),
            ("description", models.CharField(max_length=200)),
            ("unit", models.CharField(choices=[(v,v) for v in ("sq ft","lin ft","cu ft","each","hour","day","job")], max_length=12)),
            ("quantity", models.DecimalField(decimal_places=3, max_digits=12, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0.001"))])),
            ("unit_price", models.DecimalField(decimal_places=2, max_digits=13, validators=[django.core.validators.MinValueValidator(decimal.Decimal("0"))])),
            ("source", models.CharField(blank=True, max_length=200)),
            ("region", models.CharField(blank=True, max_length=80)),
            ("price_date", models.DateTimeField(blank=True, null=True)),
            ("template", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="lines", to="work_templates.worktemplate")),
        ], options={"ordering": ["pk"]}),
    ]
