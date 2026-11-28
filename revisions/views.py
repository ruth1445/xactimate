from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST
from estimates.pdf import make_pdf
from estimates.views import get_project
from .forms import RevisionForm
from .models import ProjectRevision
from .services import RevisionReport, compare, create_revision, snapshot_of_project, snapshot_of_revision

def get_revision(request, pk, number):
    project = get_project(request, pk)
    return project, get_object_or_404(ProjectRevision, project=project, number=number)

@login_required
def revision_list(request, pk):
    project = get_project(request, pk)
    return render(request, "revisions/list.html", {"project": project, "form": RevisionForm(),
        "revisions": project.revisions.all()})

@login_required
@require_POST
def revision_create(request, pk):
    project = get_project(request, pk)
    form = RevisionForm(request.POST)
    if not form.is_valid():
        return render(request, "revisions/list.html", {"project": project, "form": form,
            "revisions": project.revisions.all()}, status=400)
    rev = create_revision(project, request.user, form.cleaned_data["notes"])
    messages.success(request, f"Saved revision {rev.number}.")
    return redirect("revision_detail", pk=pk, number=rev.number)

@login_required
def revision_detail(request, pk, number):
    project, rev = get_revision(request, pk, number)
    return render(request, "revisions/detail.html", {"project": project, "rev": rev, "lines": rev.lines.all()})

@login_required
def revision_pdf(request, pk, number):
    project, rev = get_revision(request, pk, number)
    pdf = make_pdf(RevisionReport(rev), subtitle=f"Revision {rev.number} | saved {rev.created_at:%Y-%m-%d %H:%M}")
    return FileResponse(pdf, as_attachment=True, filename=f"estimate-{project.pk}-rev{rev.number}.pdf", content_type="application/pdf")

@login_required
@require_GET
def revision_compare(request, pk):
    project = get_project(request, pk)
    def load(token):
        if token == "current":
            return snapshot_of_project(project)
        try:
            number = int(token)
        except (TypeError, ValueError):
            raise Http404
        return snapshot_of_revision(get_object_or_404(ProjectRevision, project=project, number=number))
    a_token, b_token = request.GET.get("a"), request.GET.get("b", "current")
    if not a_token:
        raise Http404
    diff = compare(load(a_token), load(b_token))
    return render(request, "revisions/compare.html", {"project": project, "diff": diff,
        "a_label": "Current estimate" if a_token == "current" else f"Revision {a_token}",
        "b_label": "Current estimate" if b_token == "current" else f"Revision {b_token}",
        "revisions": project.revisions.all()})
