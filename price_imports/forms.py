from django import forms
from .models import PriceImport
from .parsing import MAX_BYTES, MAX_ROWS

class UploadForm(forms.Form):
    file = forms.FileField(label=f"Price CSV (UTF-8, up to {MAX_BYTES // 1024} KB and {MAX_ROWS} rows)",
        widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}))
    acknowledge = forms.BooleanField(label="These prices are my own (quotes, invoices, supplier lists) or I am licensed "
        "to use them. They are not copied from a proprietary pricing database.")

    def clean_file(self):
        f = self.cleaned_data["file"]
        if not (f.name or "").lower().endswith(".csv"):
            raise forms.ValidationError("Upload a .csv file.")
        return f

class ConfirmForm(forms.Form):
    duplicate_mode = forms.ChoiceField(choices=PriceImport.DUPLICATE_MODES, widget=forms.RadioSelect, required=False,
        label="How should rows that match an existing price be handled?")

    def __init__(self, *args, has_duplicates, **kwargs):
        super().__init__(*args, **kwargs)
        self.has_duplicates = has_duplicates
        self.fields["duplicate_mode"].required = has_duplicates

class SearchForm(forms.Form):
    q = forms.CharField(required=False, label="Search")
    category = forms.ChoiceField(required=False)
    region = forms.ChoiceField(required=False)
    batch = forms.ChoiceField(required=False, label="Import")

    NO_REGION = "__none__"

    def __init__(self, *args, categories, regions, imports, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = [("", "All categories")] + [(c, c) for c in categories]
        self.fields["region"].choices = [("", "All regions"), (self.NO_REGION, "No region")] + [(r, r) for r in regions if r]
        self.fields["batch"].choices = [("", "All prices"), ("imported", "Any CSV import")] + [
            (str(i.pk), f"{i.filename} · {i.completed_at:%b %d, %Y}") for i in imports]
