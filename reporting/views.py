import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods
from estimates.views import get_project
from photos.pdf import photo_story
from photos.storage import private_storage
from revisions.models import ProjectRevision
from .branding import store_logo
from .csv_export import export_csv
from .data import from_project, from_revision
from .forms import CompanyProfileForm, ReportOptionsForm
from .models import CompanyProfile
from .pdf import build_report_pdf
from .signals import delete_after_commit

def _profile(user):
    return CompanyProfile.objects.filter(owner=user).first()

@login_required
@require_http_methods(["GET", "POST"])
def branding(request):
    profile = _profile(request.user) or CompanyProfile(owner=request.user)
    old_logo = profile.logo
    form = CompanyProfileForm(*((request.POST, request.FILES) if request.method == "POST" else ()), instance=profile)
    if request.method == "POST" and form.is_valid():
        new_name = store_logo(request.user.pk, form.processed_logo) if form.processed_logo else None
        try:
            with transaction.atomic():
                obj = form.save(commit=False)
                if new_name:
                    lg = form.processed_logo
                    obj.logo, obj.logo_content_type, obj.logo_width, obj.logo_height = new_name, lg.content_type, lg.width, lg.height
                elif form.cleaned_data["remove_logo"]:
                    obj.logo, obj.logo_content_type, obj.logo_width, obj.logo_height = "", "", 0, 0
                obj.save()
                if old_logo and old_logo != obj.logo:
                    delete_after_commit(old_logo)
        except Exception:
            if new_name:
                private_storage.delete(new_name)
            raise
        messages.success(request, "Company profile saved. It is used for professional reports.")
        return redirect("reporting:branding")
    return render(request, "reporting/branding.html", {"form": form, "profile": profile})

@login_required
@require_GET
def logo(request):
    profile = _profile(request.user)
    if not profile or not profile.logo:
        raise Http404
    try:
        handle = private_storage.open(profile.logo, "rb")
    except OSError:
        raise Http404
    resp = FileResponse(handle, content_type=profile.logo_content_type or "application/octet-stream")
    resp["X-Content-Type-Options"] = "nosniff"
    return resp

def _report_for(request, project):
    """Validate options and build the report data; returns (form, report) with report None when invalid."""
    form = ReportOptionsForm(request.GET, project=project)
    if not form.is_valid():
        return form, None
    version = form.cleaned_data["version"]
    if version == "current":
        return form, from_project(project)
    revision = get_object_or_404(ProjectRevision, project=project, number=int(version))
    return form, from_revision(revision)

def _filename(report, ext):
    base = f"estimate-{report.estimate_number}" + (f"-rev{report.revision_number}" if report.revision_number else "")
    slug = re.sub(r"[^A-Za-z0-9]+", "-", report.title).strip("-")[:40]
    return f"{base}-{slug}.{ext}" if slug else f"{base}.{ext}"

@login_required
@require_GET
def report_options(request, pk):
    project = get_project(request, pk)
    return render(request, "reporting/options.html", {"project": project, "form": ReportOptionsForm(project=project),
        "profile": _profile(request.user), "photo_count": project.photos.filter(include_in_report=True).count()})

def _invalid(request, project, form):
    return render(request, "reporting/options.html", {"project": project, "form": form, "profile": _profile(request.user),
        "photo_count": project.photos.filter(include_in_report=True).count()}, status=400)

@login_required
@require_GET
def report_pdf(request, pk):
    project = get_project(request, pk)
    form, report = _report_for(request, project)
    if report is None:
        return _invalid(request, project, form)
    opts = form.cleaned_data
    photos = photo_story(project) if opts["include_photos"] else None
    pdf = build_report_pdf(report, _profile(request.user), grouping=opts["grouping"], photos=photos,
        show_sources=opts["show_sources"])
    return FileResponse(pdf, as_attachment=True, filename=_filename(report, "pdf"), content_type="application/pdf")

@login_required
@require_GET
def report_csv(request, pk):
    project = get_project(request, pk)
    form, report = _report_for(request, project)
    if report is None:
        return _invalid(request, project, form)
    resp = HttpResponse(export_csv(report), content_type="text/csv; charset=utf-8")
    resp["Content-Disposition"] = f'attachment; filename="{_filename(report, "csv")}"'
    resp["X-Content-Type-Options"] = "nosniff"
    return resp
