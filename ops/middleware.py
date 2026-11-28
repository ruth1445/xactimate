"""Phase 4 security and reliability middleware. Ordering is set in config/settings.py."""
import json
import logging
import os
import time

from django.conf import settings
from django.contrib.auth import logout
from django.db import connection
from django.http import HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.cache import add_never_cache_headers

from . import cloudflare, throttle

log = logging.getLogger("ops.security")
HEALTH_PATH = "/healthz"
BODY_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _plain(status, text, **headers):
    response = HttpResponse(text, status=status, content_type="text/plain; charset=utf-8")
    for key, value in headers.items():
        response[key.replace("_", "-")] = value
    add_never_cache_headers(response)
    return response


def health_status():
    """True when the database answers and private storage is usable. Reveals nothing else."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:  # noqa: BLE001 - any database failure means unhealthy
        log.error("Health check failed: database unavailable")
        return False
    root = settings.PRIVATE_FILES_ROOT
    if root.exists() and not (root.is_dir() and os.access(root, os.W_OK | os.X_OK)):
        log.error("Health check failed: private storage not writable")
        return False
    if not root.exists() and not os.access(root.parent, os.W_OK):
        log.error("Health check failed: private storage cannot be created")
        return False
    return True


class HealthCheckMiddleware:
    """Unauthenticated liveness/readiness probe at /healthz returning only {"status": ...}."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info != HEALTH_PATH:
            return self.get_response(request)
        if request.method not in ("GET", "HEAD"):
            return _plain(405, "Method not allowed.", Allow="GET, HEAD")
        ok = health_status()
        response = HttpResponse(json.dumps({"status": "ok" if ok else "unavailable"}),
                                status=200 if ok else 503, content_type="application/json")
        add_never_cache_headers(response)
        response["X-Content-Type-Options"] = "nosniff"
        response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
        return response


class RequestSizeLimitMiddleware:
    """Reject oversized or unsized request bodies before anything reads them."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in BODY_METHODS:
            length = request.META.get("CONTENT_LENGTH") or ""
            if length.strip():
                try:
                    size = int(length)
                except ValueError:
                    return _plain(400, "Invalid Content-Length.")
                if size < 0:
                    return _plain(400, "Invalid Content-Length.")
                if size > settings.MAX_REQUEST_BODY_BYTES:
                    log.warning("Rejected request body of %d bytes", size)
                    return _plain(413, "Request too large.")
            elif "chunked" in request.META.get("HTTP_TRANSFER_ENCODING", "").lower():
                return _plain(411, "Content-Length required.")
        return self.get_response(request)


class CloudflareAccessMiddleware:
    """When CF_ACCESS_ENABLED, require a valid Cloudflare Access JWT for an allowed identity."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.CF_ACCESS_ENABLED:
            try:
                request.access_email = cloudflare.validate_access_token(
                    request.META.get(cloudflare.HEADER, ""), team_domain=settings.CF_ACCESS_TEAM_DOMAIN,
                    audience=settings.CF_ACCESS_AUD, allowed_emails=settings.CF_ACCESS_ALLOWED_EMAILS,
                    leeway=settings.CF_ACCESS_LEEWAY_SECONDS)
            except cloudflare.AccessDenied as exc:
                log.warning("Cloudflare Access validation failed reason=%s path=%s", exc, request.path_info)
                return _plain(403, "Access denied.")
        return self.get_response(request)


class MaintenanceModeMiddleware:
    """Serve 503 while the maintenance flag file exists (set automatically during restores)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if settings.MAINTENANCE_FLAG_PATH.exists():
            return _plain(503, "Estimate Desk is temporarily unavailable for maintenance.", Retry_After="120")
        return self.get_response(request)


class SessionTimeoutMiddleware:
    """Sign the user out after an idle period or an absolute session lifetime."""

    TOUCH_INTERVAL = 60

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, "user", None)
        if user is not None and user.is_authenticated:
            now = int(time.time())
            session = request.session
            started = session.get("_ops_auth_started", now)
            last = session.get("_ops_last_activity", now)
            if (now - last > settings.SESSION_IDLE_TIMEOUT_SECONDS
                    or now - started > settings.SESSION_ABSOLUTE_TIMEOUT_SECONDS):
                logout(request)
                log.info("Session expired by timeout")
            else:
                session.setdefault("_ops_auth_started", started)
                if now - last >= self.TOUCH_INTERVAL or "_ops_last_activity" not in session:
                    session["_ops_last_activity"] = now
        return self.get_response(request)


class LoginRateLimitMiddleware:
    """Refuse sign-in attempts while the username or client address is locked out."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "POST" and request.path_info == reverse("login"):
            wait = throttle.seconds_locked(request, request.POST.get("username", ""))
            if wait:
                log.warning("Sign-in refused: rate limit active")
                response = render(request, "ops/locked.html", {"minutes": max(1, round(wait / 60))}, status=429)
                response["Retry-After"] = str(wait)
                return response
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Add CSP, Permissions-Policy and CORP unless a view has set its own value."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", settings.CONTENT_SECURITY_POLICY)
        response.headers.setdefault("Permissions-Policy", settings.PERMISSIONS_POLICY)
        response.headers.setdefault("Cross-Origin-Resource-Policy", "same-origin")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response
