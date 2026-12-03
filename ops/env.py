"""Environment parsing and production validation (Phase 4).

Kept free of Django imports so config/settings.py can call it before Django is configured,
and so tests can exercise it with plain dictionaries.
"""
import os
import re
from pathlib import PurePosixPath

TRUE_VALUES = {"1", "true", "yes", "on"}
INSECURE_SECRET_MARKERS = ("development-only", "django-insecure", "changeme", "change-me", "secret", "example")
TEAM_DOMAIN_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.cloudflareaccess\.com$")
EMAIL_RE = re.compile(r"^[^@\s,]+@[^@\s,]+\.[^@\s,]+$")
HOST_RE = re.compile(r"^\.?[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)*$")
RENDER_DISK_ROOT = "/var/data"


def env_bool(name, default=False, environ=None):
    environ = os.environ if environ is None else environ
    value = environ.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in TRUE_VALUES


def env_int(name, default, environ=None, minimum=0):
    environ = os.environ if environ is None else environ
    raw = environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be an integer.") from None
    if value < minimum:
        raise ValueError(f"{name} must be at least {minimum}.")
    return value


def env_list(name, environ=None):
    environ = os.environ if environ is None else environ
    return [v.strip() for v in environ.get(name, "").split(",") if v.strip()]


def _under(path, root):
    try:
        PurePosixPath(path).relative_to(root)
        return True
    except ValueError:
        return False


def validate_debug_allowed(environ):
    """Debug mode must never be combined with a hosted (Render) environment."""
    if env_bool("DJANGO_DEBUG", environ=environ) and environ.get("RENDER", "").lower() == "true":
        return ["DJANGO_DEBUG must not be enabled on Render."]
    return []


def validate_production(environ):
    """Return a list of human-readable problems with a production (DEBUG off) environment."""
    errors = validate_debug_allowed(environ)
    on_render = environ.get("RENDER", "").lower() == "true"

    secret = environ.get("DJANGO_SECRET_KEY", "")
    if not secret:
        errors.append("DJANGO_SECRET_KEY is required.")
    elif len(secret) < 50 or len(set(secret)) < 10:
        errors.append("DJANGO_SECRET_KEY must be at least 50 characters with at least 10 distinct characters.")
    elif any(marker in secret.lower() for marker in INSECURE_SECRET_MARKERS):
        errors.append("DJANGO_SECRET_KEY looks like a placeholder; generate a random value.")

    hosts = env_list("DJANGO_ALLOWED_HOSTS", environ)
    if not hosts:
        errors.append("DJANGO_ALLOWED_HOSTS must list the production host name(s).")
    for host in hosts:
        if host == "*" or "://" in host or "/" in host or not HOST_RE.match(host.lower()):
            errors.append(f"DJANGO_ALLOWED_HOSTS entry {host!r} must be a bare host name (no scheme, path or '*').")

    origins = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", environ)
    if not origins:
        errors.append("DJANGO_CSRF_TRUSTED_ORIGINS must list the HTTPS origin(s), e.g. https://estimates.example.com.")
    for origin in origins:
        if not origin.startswith("https://") or "*" in origin or origin.rstrip("/").count("/") > 2:
            errors.append(f"DJANGO_CSRF_TRUSTED_ORIGINS entry {origin!r} must be an exact https:// origin.")

    paths = {}
    for name in ("DATABASE_PATH", "PRIVATE_FILES_PATH", "BACKUP_DIR"):
        value = environ.get(name, "")
        if name == "DATABASE_PATH" and not value:
            errors.append("DATABASE_PATH is required in production (absolute path on the persistent disk).")
            continue
        if value:
            if not value.startswith("/"):
                errors.append(f"{name} must be an absolute path.")
            elif on_render and not _under(value, RENDER_DISK_ROOT):
                errors.append(f"{name} must be under {RENDER_DISK_ROOT} (the persistent disk) on Render.")
            paths[name] = value
    private, backups = paths.get("PRIVATE_FILES_PATH"), paths.get("BACKUP_DIR")
    if private and backups and (_under(backups, private) or _under(private, backups)):
        errors.append("BACKUP_DIR and PRIVATE_FILES_PATH must not contain one another.")

    if env_bool("CF_ACCESS_ENABLED", environ=environ):
        team = environ.get("CF_ACCESS_TEAM_DOMAIN", "").strip().lower()
        if not TEAM_DOMAIN_RE.match(team):
            errors.append("CF_ACCESS_TEAM_DOMAIN must look like <team>.cloudflareaccess.com.")
        if len(environ.get("CF_ACCESS_AUD", "").strip()) < 32:
            errors.append("CF_ACCESS_AUD must be the Access application's Audience (AUD) tag.")
        emails = env_list("CF_ACCESS_ALLOWED_EMAILS", environ)
        if not emails or not all(EMAIL_RE.match(e) for e in emails):
            errors.append("CF_ACCESS_ALLOWED_EMAILS must list the authorized e-mail address(es).")
    elif env_bool("DJANGO_REQUIRE_CF_ACCESS", environ=environ):
        errors.append("DJANGO_REQUIRE_CF_ACCESS is set but CF_ACCESS_ENABLED is not.")

    for name in ("DJANGO_HSTS_SECONDS", "LOGIN_FAILURE_LIMIT_USER", "LOGIN_FAILURE_LIMIT_IP",
                 "LOGIN_FAILURE_WINDOW_SECONDS", "LOGIN_LOCKOUT_SECONDS", "SESSION_IDLE_TIMEOUT_SECONDS",
                 "SESSION_ABSOLUTE_TIMEOUT_SECONDS", "MAX_REQUEST_BODY_BYTES", "TRUSTED_PROXY_COUNT", "BACKUP_KEEP"):
        try:
            env_int(name, 0, environ)
        except ValueError as exc:
            errors.append(str(exc))
    return errors
