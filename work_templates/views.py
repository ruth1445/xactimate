from decimal import Decimal
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db import transaction
from django.db.models import Q, Count
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST
from estimates.models import Project, EstimateLine
from estimates.forms import CatalogueLineForm
from .models import WorkTemplate, TemplateLine
from .forms import TemplateForm, FromProjectForm, TemplateLineForm, ApplyForm

COPY_FIELDS = ("area", "description", "unit", "quantity", "unit_price", "source", "region", "price_date")

def copy_line(line):
    return {field: getattr(line, field) for field in COPY_FIELDS}

def owned(request, pk):
    return get_object_or_404(WorkTemplate, pk=pk, owner=request.user)

def touch(template):
    WorkTemplate.objects.filter(pk=template.pk).update(updated_at=timezone.now())

def show_form(request, form, title, pk=None, hint=""):
    cancel = reverse("work_templates:detail", args=[pk]) if pk else reverse("work_templates:index")
    return render(request, "work_templates/form.html", {"form": form, "title": title, "cancel": cancel, "hint": hint})

@login_required
def index(request):
    q = request.GET.get("q", "").strip()
    items = WorkTemplate.objects.filter(owner=request.user).annotate(line_count=Count("lines"))
    if q:
        items = items.filter(Q(name__icontains=q) | Q(description__icontains=q))
    return render(request, "work_templates/index.html", {"items": items, "q": q})

@login_required
@require_http_methods(["GET", "POST"])
def edit(request, pk=None):
    template = owned(request, pk) if pk else WorkTemplate(owner=request.user)
    form = TemplateForm(request.POST if request.method == "POST" else None, instance=template)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("work_templates:detail", pk=template.pk)
    return show_form(request, form, "Edit template" if pk else "New template", pk)

@login_required
@require_http_methods(["GET", "POST"])
def from_project(request):
    form = FromProjectForm(request.POST if request.method == "POST" else None, user=request.user)
    if request.method == "POST" and form.is_valid():
        project = form.cleaned_data["project"]
        with transaction.atomic():
            template = form.save(commit=False)
            template.owner = request.user
            template.save()
            TemplateLine.objects.bulk_create([TemplateLine(template=template, **copy_line(line)) for line in project.lines.all()])
        messages.success(request, "Work items copied. Review quantities, prices and any customer-specific wording before reuse.")
        return redirect("work_templates:detail", pk=template.pk)
    return show_form(request, form, "Save project as template", hint="Copies work items and saved prices only. Customer, address, claim, project notes and rates are not copied. Check line descriptions and sources for customer-specific text.")

@login_required
def detail(request, pk):
    template = owned(request, pk)
    lines = list(template.lines.all())
    return render(request, "work_templates/detail.html", {"item": template, "lines": lines,
        "subtotal": sum((line.amount for line in lines), Decimal("0.00"))})

@login_required
@require_http_methods(["GET", "POST"])
def line_edit(request, pk, line_pk=None):
    template = owned(request, pk)
    line = get_object_or_404(template.lines, pk=line_pk) if line_pk else TemplateLine(template=template)
    before = (line.description, line.unit, line.unit_price, line.source, line.region)
    form = TemplateLineForm(request.POST if request.method == "POST" else None, instance=line)
    if request.method == "POST" and form.is_valid():
        line = form.save(commit=False)
        after = (line.description, line.unit, line.unit_price, line.source, line.region)
        if not line_pk or before != after:
            line.price_date = timezone.now()
        line.save()
        touch(template)
        return redirect("work_templates:detail", pk=pk)
    return show_form(request, form, "Edit work item" if line_pk else "Custom work item", pk)

@login_required
@require_http_methods(["GET", "POST"])
def catalogue(request, pk):
    template = owned(request, pk)
    form = CatalogueLineForm(request.POST if request.method == "POST" else None, user=request.user)
    if request.method == "POST" and form.is_valid():
        item = form.cleaned_data["item"]
        TemplateLine.objects.create(template=template, area=form.cleaned_data["area"], description=item.description,
            unit=item.unit, quantity=form.cleaned_data["quantity"], unit_price=item.unit_price, source=item.source,
            region=item.region, price_date=item.updated_at)
        touch(template)
        return redirect("work_templates:detail", pk=pk)
    return show_form(request, form, "Add from price library", pk, "Prices are copied, not linked. Review saved prices before applying a template.")

@login_required
@require_http_methods(["GET", "POST"])
def apply(request, pk):
    template = owned(request, pk)
    form = ApplyForm(request.POST if request.method == "POST" else None, user=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            project = get_object_or_404(Project, pk=form.cleaned_data["project"].pk, owner=request.user)
            if project.status == "complete":
                form.add_error("project", "Choose a project that is not completed.")
            else:
                lines = list(template.lines.all())
                if not lines:
                    messages.error(request, "Add at least one work item first.")
                    return redirect("work_templates:detail", pk=pk)
                EstimateLine.objects.bulk_create([EstimateLine(project=project, **copy_line(line)) for line in lines])
                Project.objects.filter(pk=project.pk).update(updated_at=timezone.now())
                messages.success(request, f"Added {len(lines)} work items. Review saved prices, quantities and possible duplicates.")
                return redirect("project_detail", pk=project.pk)
    return show_form(request, form, "Apply template to project", pk, "Items will be appended, not merged or replaced. Existing estimate rates stay unchanged. Applying again will add another copy.")

@login_required
@require_POST
def line_delete(request, pk, line_pk):
    template = owned(request, pk)
    get_object_or_404(template.lines, pk=line_pk).delete()
    touch(template)
    return redirect("work_templates:detail", pk=pk)

@login_required
@require_POST
def delete(request, pk):
    owned(request, pk).delete()
    messages.success(request, "Template deleted. Existing estimates were not changed.")
    return redirect("work_templates:index")
