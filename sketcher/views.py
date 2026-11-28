import json
from functools import lru_cache
from pathlib import Path
from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.middleware.csrf import get_token
from django.shortcuts import render
from django.urls import reverse
from django.utils.safestring import mark_safe
from django.views.decorators.http import require_GET, require_http_methods
from estimates.views import get_project
from . import mock
from .conf import api_mode, mock_enabled


ASSETS = Path(__file__).resolve().parent / "static" / "sketcher"


def _read_asset(name):
    return mark_safe((ASSETS / name).read_text(encoding="utf-8"))


_cached_asset = lru_cache(maxsize=None)(_read_asset)


def asset(name):
    """Editor JS/CSS is inlined (no static hosting or third-party CDN needed); cached outside DEBUG."""
    return _read_asset(name) if settings.DEBUG else _cached_asset(name)


def measurements_api_url(pk):
    # Shared contract: /projects/<id>/measurements/api/ (built from project_detail so a script prefix is honoured).
    return reverse("project_detail", args=[pk]) + "measurements/api/"


@login_required
@require_GET
def editor(request, pk):
    project = get_project(request, pk)  # 404 unless the signed-in user owns the project
    mode = api_mode()
    api_url = measurements_api_url(pk) if mode == "measurements" else (
        reverse("sketcher:mock_api", args=[pk]) if mock_enabled() else None)
    config = {
        "apiUrl": api_url,
        "mode": mode,
        "csrfToken": get_token(request),
        "projectTitle": project.title,
        "projectUrl": reverse("project_detail", args=[pk]),
        "loginUrl": reverse("login"),
    }
    return render(request, "sketcher/editor.html", {"project": project, "config": config, "mode": mode,
        "editor_css": asset("editor.css"), "editor_js": asset("editor.js")})


@login_required
@require_http_methods(["GET", "PUT"])
def mock_api(request, pk):
    """Development-only implementation of the shared contract, stored in the session."""
    if not mock_enabled():
        raise Http404("The mock measurements API is disabled.")
    project = get_project(request, pk)
    key = f"sketcher_mock_rooms_{project.pk}"
    if request.method == "GET":
        return JsonResponse(mock.payload(request.session.get(key, [])))
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"errors": ["Body must be valid JSON."]}, status=400)
    rooms, errors = mock.validate(data)
    if errors:
        return JsonResponse({"errors": errors[:50]}, status=400)
    request.session[key] = rooms
    return JsonResponse(mock.payload(rooms))
