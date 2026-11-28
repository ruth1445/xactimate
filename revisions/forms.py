from django import forms

class RevisionForm(forms.Form):
    notes = forms.CharField(max_length=500, required=False, label="Revision notes",
        widget=forms.Textarea(attrs={"rows": 2}), help_text="What changed or why you are saving this version.")
