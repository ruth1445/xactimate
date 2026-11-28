import re
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import FileResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_http_methods, require_POST
from estimates.pdf import make_pdf
from .forms import PhotoMetaForm, PhotoUploadForm
from .models import MAX_PHOTOS_PER_PROJECT, ProjectPhoto
from .pdf import photo_story

def get_project(request, pk):
    from estimates.views import get_project as gp
    return gp(request, pk)

def get_photo(request, pk, photo_pk):
    project = get_project(request, pk)
    return project, get_object_or_404(project.photos, pk=photo_pk)

@login_required
@require_http_methods(["GET", "POST"])
def photo_list(request, pk):
    project = get_project(request, pk)
    count = project.photos.count()
    form = PhotoUploadForm(*((request.POST, request.FILES) if request.method == "POST" else ()))
    if request.method == "POST":
        if count >= MAX_PHOTOS_PER_PROJECT:
            form.add_error(None, f"A project can hold at most {MAX_PHOTOS_PER_PROJECT} photographs.")
        elif form.is_valid():
            meta = form.cleaned_data
            ProjectPhoto.create_from(project, form.processed, form.cleaned_data["image"].name,
                caption=meta["caption"], room=meta["room"], notes=meta["notes"], include_in_report=meta["include_in_report"])
            messages.success(request, "Photograph uploaded.")
            return redirect("photo_list", pk=pk)
    return render(request, "photos/list.html", {"project": project, "photos": project.photos.all(), "form": form,
        "count": count, "limit": MAX_PHOTOS_PER_PROJECT})

@login_required
@require_http_methods(["GET", "POST"])
def photo_edit(request, pk, photo_pk):
    project, photo = get_photo(request, pk, photo_pk)
    form = PhotoMetaForm(request.POST if request.method == "POST" else None, instance=photo)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Photograph details saved.")
        return redirect("photo_list", pk=pk)
    return render(request, "photos/edit.html", {"project": project, "photo": photo, "form": form})

@login_required
@require_POST
def photo_delete(request, pk, photo_pk):
    _, photo = get_photo(request, pk, photo_pk)
    photo.delete()
    messages.success(request, "Photograph deleted.")
    return redirect("photo_list", pk=pk)

def _send(handle, content_type, filename=None, attachment=False):
    resp = FileResponse(handle, content_type=content_type, as_attachment=attachment, filename=filename)
    resp["X-Content-Type-Options"] = "nosniff"
    return resp

@login_required
def photo_image(request, pk, photo_pk):
    _, photo = get_photo(request, pk, photo_pk)
    return _send(photo.open_image(), photo.content_type)

@login_required
def photo_thumb(request, pk, photo_pk):
    _, photo = get_photo(request, pk, photo_pk)
    return _send(photo.open_thumbnail(), "image/jpeg")

@login_required
def photo_download(request, pk, photo_pk):
    _, photo = get_photo(request, pk, photo_pk)
    base = re.sub(r"[^A-Za-z0-9_-]+", "-", photo.room or photo.caption or "photo").strip("-")[:40] or "photo"
    return _send(photo.open_image(), photo.content_type, f"{base}-{photo.pk}.{photo.extension}", attachment=True)

@login_required
def project_pdf_with_photos(request, pk):
    project = get_project(request, pk)
    pdf = make_pdf(project, extra_story=photo_story(project))
    return FileResponse(pdf, as_attachment=True, filename=f"estimate-{project.pk}-photos.pdf", content_type="application/pdf")
