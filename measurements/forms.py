from decimal import Decimal
from django import forms
from estimates.models import PriceItem
from . import geometry
from .models import MeasurementSettings, Room, Opening, QUANTITY_CHOICES


class WasteForm(forms.ModelForm):
    class Meta:
        model = MeasurementSettings
        fields = ["waste_pct"]


class RoomForm(forms.ModelForm):
    class Meta:
        model = Room
        fields = ["name", "width", "length", "height"]
        labels = {"width": "Width (in)", "length": "Length (in)", "height": "Ceiling height (in)"}


class OpeningForm(forms.ModelForm):
    class Meta:
        model = Opening
        fields = ["kind", "wall", "offset", "width", "height"]
        labels = {"offset": "Offset (in)", "width": "Width (in)", "height": "Height (in)"}
        help_texts = {"offset": ""}


class BaseOpeningFormSet(forms.BaseInlineFormSet):
    def kept_forms(self):
        return [f for f in self.forms if f.cleaned_data and not f.cleaned_data.get("DELETE")]


OpeningFormSet = forms.inlineformset_factory(Room, Opening, form=OpeningForm, formset=BaseOpeningFormSet,
    extra=2, can_delete=True, max_num=geometry.MAX_OPENINGS_PER_ROOM, validate_max=True)


def check_room(room_form, formset):
    """Run the shared geometry checks; attach errors to the forms. Returns True when valid."""
    kept = formset.kept_forms()
    data = room_form.cleaned_data
    spec = geometry.RoomSpec(data["width"], data["length"], data["height"], tuple(
        geometry.OpeningSpec(f.cleaned_data["kind"], f.cleaned_data["wall"], f.cleaned_data["offset"],
                             f.cleaned_data["width"], f.cleaned_data["height"]) for f in kept))
    errors = geometry.opening_errors(spec)
    for index, message in errors:
        kept[index].add_error(None, message)
    return not errors


class ConvertForm(forms.Form):
    room = forms.ModelChoiceField(queryset=Room.objects.none())
    quantity_kind = forms.ChoiceField(label="Measured quantity", choices=QUANTITY_CHOICES)
    item = forms.ModelChoiceField(label="Price library item", queryset=PriceItem.objects.none(),
        help_text="The item's unit must match the measurement (sq ft or lin ft).")
    waste_pct = forms.DecimalField(label="Material waste %", max_digits=5, decimal_places=2,
        min_value=Decimal("0"), max_value=Decimal("100"))
    area = forms.CharField(max_length=80, required=False, help_text="Defaults to the room name.")

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["room"].queryset = Room.objects.filter(project=project)
        self.fields["item"].queryset = PriceItem.objects.filter(owner=project.owner, unit__in=("sq ft", "lin ft"))

    def clean(self):
        data = super().clean()
        room, kind, item, waste = (data.get(k) for k in ("room", "quantity_kind", "item", "waste_pct"))
        if None in (room, kind, item, waste):
            return data
        unit = geometry.QUANTITIES[kind][1]
        if item.unit != unit:
            self.add_error("item", f"This measurement is in {unit}; choose a {unit} price item.")
            return data
        data["base_quantity"] = room.quantities()[kind]
        data["quantity"] = geometry.with_waste(data["base_quantity"], waste)
        data["unit"] = unit
        if data["quantity"] < geometry.QUANTITY_STEP:
            self.add_error("quantity_kind", "This measurement is zero; nothing to add.")
        data["area"] = data.get("area") or room.name
        return data
