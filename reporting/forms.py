from django import forms
from .branding import MAX_LOGO_BYTES, process_logo
from .data import GROUPINGS
from .models import CompanyProfile

class CompanyProfileForm(forms.ModelForm):
    logo_upload = forms.FileField(required=False, label=f"Logo (JPEG or PNG, up to {MAX_LOGO_BYTES // (1024 * 1024)} MB)",
        help_text="Stored privately and shown only in your reports.",
        widget=forms.ClearableFileInput(attrs={"accept": ".jpg,.jpeg,.png,image/jpeg,image/png"}))
    remove_logo = forms.BooleanField(required=False, label="Remove current logo")

    class Meta:
        model = CompanyProfile
        fields = ["company_name", "contact_name", "address", "phone", "email", "website", "license_number", "report_footer"]
        widgets = {"address": forms.Textarea(attrs={"rows": 3}), "report_footer": forms.Textarea(attrs={"rows": 4})}

    processed_logo = None

    def clean_logo_upload(self):
        upload = self.cleaned_data.get("logo_upload")
        if upload:
            self.processed_logo = process_logo(upload)
        return upload

    def clean(self):
        data = super().clean()
        if data.get("logo_upload") and data.get("remove_logo"):
            raise forms.ValidationError("Choose either a new logo or removal, not both.")
        return data

class ReportOptionsForm(forms.Form):
    version = forms.ChoiceField(label="Estimate version", initial="current")
    grouping = forms.ChoiceField(choices=GROUPINGS, initial="room_category", label="Group itemized costs by")
    show_sources = forms.BooleanField(required=False, initial=True, label="Show price source, region and date under each item")
    include_photos = forms.BooleanField(required=False, initial=False, label="Add photo appendix (current estimate only)")

    def __init__(self, *args, project, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["version"].choices = [("current", "Current estimate")] + [
            (str(r.number), f"Revision {r.number} · saved {r.created_at:%b %d, %Y}") for r in project.revisions.all()]

    def clean(self):
        data = super().clean()
        if data.get("include_photos") and data.get("version") not in (None, "current"):
            raise forms.ValidationError("Revisions do not store photographs; choose the current estimate for a photo appendix.")
        return data
