"""Where the floor plan editor loads and saves its rooms.

The sketcher owns no persistence. Rooms belong to the ``measurements`` app, which serves
``GET``/``PUT /projects/<id>/measurements/api/``. Until that app is installed the editor can
talk to a development-only mock (see ``mock.py``) that keeps the plan in the user's session.

Settings:
    SKETCHER_API_MODE: "auto" (default), "measurements" or "mock". "auto" picks
        "measurements" when an app labelled ``measurements`` is installed, otherwise "mock".
    SKETCHER_ALLOW_MOCK_API: allow the mock when DEBUG is off (default False). Never enable
        this in production: mock data lives in the session and is lost at sign-out.
"""
from django.apps import apps
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured

MODES = ("auto", "measurements", "mock")


def api_mode():
    mode = getattr(settings, "SKETCHER_API_MODE", "auto") or "auto"
    if mode not in MODES:
        raise ImproperlyConfigured(f"SKETCHER_API_MODE must be one of {', '.join(MODES)}.")
    if mode == "auto":
        return "measurements" if apps.is_installed("measurements") else "mock"
    return mode


def mock_enabled():
    return api_mode() == "mock" and (settings.DEBUG or getattr(settings, "SKETCHER_ALLOW_MOCK_API", False))
