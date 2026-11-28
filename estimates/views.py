from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods, require_POST
from django.utils import timezone
from .models import Project, PriceItem, EstimateLine
from .forms import ProjectForm, PriceForm, LineForm, CatalogueLineForm
from .pdf import make_pdf

def get_project(request, pk):
    return get_object_or_404(Project, pk=pk, owner=request.user)

def form_page(request, form, title, cancel):
    return render(request, "form.html", {"form": form, "title": title, "cancel": cancel})

@login_required
def dashboard(request):
    all_projects = Project.objects.filter(owner=request.user)
    q = request.GET.get("q", "").strip()
    projects = all_projects
    if q:
        projects = projects.filter(Q(title__icontains=q) | Q(customer__icontains=q) | Q(claim_number__icontains=q) | Q(address__icontains=q))
    return render(request, "dashboard.html", {"projects": projects, "q": q,
        "count": all_projects.count(), "draft_count": all_projects.filter(status="draft").count(),
        "complete_count": all_projects.filter(status="complete").count()})

@login_required
@require_http_methods(["GET", "POST"])
def project_edit(request, pk=None):
    project = get_project(request, pk) if pk is not None else Project(owner=request.user)
    form = ProjectForm(request.POST if request.method == "POST" else None, instance=project)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Project saved.")
        return redirect("project_detail", pk=project.pk)
    from django.urls import reverse
    cancel = reverse("project_detail", args=[pk]) if pk else reverse("dashboard")
    return form_page(request, form, "Edit project" if pk else "New project", cancel)

@login_required
def project_detail(request, pk):
    project = get_project(request, pk)
    return render(request, "project.html", {"project": project, "lines": project.lines.all(), "totals": project.totals()})

@login_required
@require_http_methods(["GET", "POST"])
def line_edit(request, pk, line_pk=None):
    project = get_project(request, pk)
    line = get_object_or_404(project.lines, pk=line_pk) if line_pk else EstimateLine(project=project)
    before = (line.description, line.unit, line.unit_price, line.source, line.region)
    form = LineForm(request.POST if request.method == "POST" else None, instance=line)
    if request.method == "POST" and form.is_valid():
        saved = form.save(commit=False)
        after = (saved.description, saved.unit, saved.unit_price, saved.source, saved.region)
        if not line_pk or before != after:
            saved.price_date = timezone.now()
        saved.save()
        Project.objects.filter(pk=pk).update(updated_at=timezone.now())
        messages.success(request, "Line item saved.")
        return redirect("project_detail", pk=pk)
    from django.urls import reverse
    return form_page(request, form, "Edit line item" if line_pk else "Custom line item", reverse("project_detail", args=[pk]))

@login_required
@require_http_methods(["GET", "POST"])
def line_from_catalogue(request, pk):
    project = get_project(request, pk)
    form = CatalogueLineForm(request.POST if request.method == "POST" else None, user=request.user)
    if request.method == "POST" and form.is_valid():
        item = form.cleaned_data["item"]
        EstimateLine.objects.create(project=project, area=form.cleaned_data["area"], description=item.description,
            unit=item.unit, quantity=form.cleaned_data["quantity"], unit_price=item.unit_price,
            source=item.source, region=item.region, price_date=item.updated_at)
        Project.objects.filter(pk=pk).update(updated_at=timezone.now())
        messages.success(request, "Catalogue item copied into estimate.")
        return redirect("project_detail", pk=pk)
    from django.urls import reverse
    return form_page(request, form, "Add from price library", reverse("project_detail", args=[pk]))

@login_required
@require_POST
def line_delete(request, pk, line_pk):
    project = get_project(request, pk)
    get_object_or_404(project.lines, pk=line_pk).delete()
    Project.objects.filter(pk=pk).update(updated_at=timezone.now())
    messages.success(request, "Line item removed.")
    return redirect("project_detail", pk=pk)

@login_required
def prices(request):
    q = request.GET.get("q", "").strip()
    items = PriceItem.objects.filter(owner=request.user)
    if q:
        items = items.filter(Q(description__icontains=q) | Q(category__icontains=q) | Q(region__icontains=q))
    return render(request, "prices.html", {"items": items, "q": q})

@login_required
@require_http_methods(["GET", "POST"])
def price_edit(request, pk=None):
    item = get_object_or_404(PriceItem, pk=pk, owner=request.user) if pk else PriceItem(owner=request.user)
    form = PriceForm(request.POST if request.method == "POST" else None, instance=item)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Price saved. Existing estimate line prices have not changed.")
        return redirect("prices")
    from django.urls import reverse
    return form_page(request, form, "Edit price" if pk else "New catalogue price", reverse("prices"))

@login_required
def project_pdf(request, pk):
    project = get_project(request, pk)
    return FileResponse(make_pdf(project), as_attachment=True, filename=f"estimate-{project.pk}.pdf", content_type="application/pdf")
