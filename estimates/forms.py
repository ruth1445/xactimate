from decimal import Decimal
from django import forms
from .models import Project, PriceItem, EstimateLine

class ProjectForm(forms.ModelForm):
    class Meta:
        model = Project
        fields = ["title", "customer", "address", "claim_number", "damage_type", "status", "notes", "overhead_pct", "profit_pct", "tax_pct"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}

class PriceForm(forms.ModelForm):
    class Meta:
        model = PriceItem
        fields = ["category", "description", "unit", "material", "labor", "equipment", "source", "region"]

class LineForm(forms.ModelForm):
    class Meta:
        model = EstimateLine
        fields = ["area", "description", "unit", "quantity", "unit_price", "source", "region"]

class CatalogueLineForm(forms.Form):
    item = forms.ModelChoiceField(queryset=PriceItem.objects.none())
    area = forms.CharField(max_length=80, required=False)
    quantity = forms.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"))

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["item"].queryset = PriceItem.objects.filter(owner=user)
