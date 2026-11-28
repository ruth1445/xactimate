from django import forms
from estimates.models import Project
from estimates.forms import CatalogueLineForm
from .models import WorkTemplate, TemplateLine

class TemplateForm(forms.ModelForm):
    class Meta:
        model = WorkTemplate
        fields = ["name", "description"]

class FromProjectForm(TemplateForm):
    project = forms.ModelChoiceField(queryset=Project.objects.none())

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.filter(owner=user)

class TemplateLineForm(forms.ModelForm):
    class Meta:
        model = TemplateLine
        fields = ["area", "description", "unit", "quantity", "unit_price", "source", "region"]

class ApplyForm(forms.Form):
    project = forms.ModelChoiceField(queryset=Project.objects.none())
    confirm = forms.BooleanField(label="Append all template items at their saved quantities and prices. I will review the resulting estimate.")

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["project"].queryset = Project.objects.filter(owner=user).exclude(status="complete")
