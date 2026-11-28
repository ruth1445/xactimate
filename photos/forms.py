from django import forms
from .images import process_upload
from .models import ProjectPhoto

class PhotoMetaForm(forms.ModelForm):
    class Meta:
        model = ProjectPhoto
        fields = ["caption", "room", "notes", "include_in_report"]
        widgets = {"notes": forms.Textarea(attrs={"rows": 3})}
        labels = {"notes": "Inspection notes", "include_in_report": "Include in PDF report"}

class PhotoUploadForm(PhotoMetaForm):
    image = forms.FileField(label="Photograph (JPEG or PNG, up to 10 MB)",
        widget=forms.ClearableFileInput(attrs={"accept": ".jpg,.jpeg,.png,image/jpeg,image/png"}))
    field_order = ["image", "caption", "room", "notes", "include_in_report"]

    def clean_image(self):
        self.processed = process_upload(self.cleaned_data["image"])
        return self.cleaned_data["image"]
