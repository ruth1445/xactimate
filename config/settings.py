import os
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.getenv("DJANGO_DEBUG") == "1"
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY before starting.")
    SECRET_KEY = "development-only-not-for-deployment"

ALLOWED_HOSTS = ["localhost", "127.0.0.1"] if DEBUG else []
ALLOWED_HOSTS += [v.strip() for v in os.getenv("DJANGO_ALLOWED_HOSTS", "").split(",") if v.strip()]
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
CSRF_TRUSTED_ORIGINS = [v.strip() for v in os.getenv("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if v.strip()]
INSTALLED_APPS = [
    "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions",
    "django.contrib.messages", "django.contrib.staticfiles", "estimates",
    "photos", "revisions", "work_templates", "measurements", "sketcher", "reporting", "price_imports",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "estimates.middleware.PrivateResponses",
]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
    "NAME": os.getenv("DATABASE_PATH", str(BASE_DIR / "db.sqlite3")),
    "OPTIONS": {"timeout": 20}}}
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "America/New_York"
USE_TZ = True
USE_I18N = True
STATIC_URL = "/static/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "login"
SESSION_COOKIE_AGE = 8 * 60 * 60
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
SECURE_CONTENT_TYPE_NOSNIFF = True
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = True
    SECURE_HSTS_SECONDS = 3600
    if os.getenv("RENDER") == "true":
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Phase 2 (claude): private, non-public storage for uploaded photographs. Never under STATIC/MEDIA.
# Defaults to a "private" folder beside the database file so it lands on the persistent disk in production.
PRIVATE_FILES_ROOT = Path(os.getenv("PRIVATE_FILES_PATH") or (
    Path(os.environ["DATABASE_PATH"]).parent / "private" if os.getenv("DATABASE_PATH") else BASE_DIR / "private_files"))

# ---------------------------------------------------------------------------
# Phase 4 (release): deployment, security and reliability. Additive block; app
# registrations and middleware above are preserved and extended, never replaced.
# ---------------------------------------------------------------------------
from ops.env import env_bool, env_int, env_list, validate_debug_allowed, validate_production  # noqa: E402

_env_errors = validate_debug_allowed(os.environ) if DEBUG else validate_production(os.environ)
if _env_errors:
    raise ImproperlyConfigured("Unsafe environment configuration:\n- " + "\n- ".join(_env_errors))

INSTALLED_APPS += ["ops"]

# Health check first so platform probes never depend on Host validation, redirects or sessions.
MIDDLEWARE.insert(0, "ops.middleware.HealthCheckMiddleware")
_after_security = MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1
MIDDLEWARE[_after_security:_after_security] = [
    "ops.middleware.RequestSizeLimitMiddleware",
    "ops.middleware.CloudflareAccessMiddleware",
    "ops.middleware.MaintenanceModeMiddleware",
]
_after_auth = MIDDLEWARE.index("django.contrib.auth.middleware.AuthenticationMiddleware") + 1
MIDDLEWARE[_after_auth:_after_auth] = [
    "ops.middleware.SessionTimeoutMiddleware",
    "ops.middleware.LoginRateLimitMiddleware",
]
MIDDLEWARE.append("ops.middleware.SecurityHeadersMiddleware")

ON_RENDER = os.getenv("RENDER", "").lower() == "true"

# Optional Cloudflare Access identity validation at the origin (blocks direct-origin bypass).
CF_ACCESS_ENABLED = env_bool("CF_ACCESS_ENABLED")
CF_ACCESS_TEAM_DOMAIN = os.getenv("CF_ACCESS_TEAM_DOMAIN", "").strip().lower()
CF_ACCESS_AUD = os.getenv("CF_ACCESS_AUD", "").strip()
CF_ACCESS_ALLOWED_EMAILS = [e.lower() for e in env_list("CF_ACCESS_ALLOWED_EMAILS")]
CF_ACCESS_LEEWAY_SECONDS = 30
# The onrender.com hostname is only accepted when explicitly allowed (default: allowed until Access is on).
if not env_bool("DJANGO_ALLOW_RENDER_HOSTNAME", default=not CF_ACCESS_ENABLED):
    ALLOWED_HOSTS = [h for h in ALLOWED_HOSTS if h != os.getenv("RENDER_EXTERNAL_HOSTNAME")]

# Client IP: number of trusted reverse proxies appending to X-Forwarded-For (Render's edge = 1).
TRUSTED_PROXY_COUNT = env_int("TRUSTED_PROXY_COUNT", 1 if ON_RENDER else 0)

# Login rate limiting (persistent, survives restarts; keys are HMACs, never raw usernames or IPs).
LOGIN_FAILURE_LIMIT_USER = env_int("LOGIN_FAILURE_LIMIT_USER", 5, minimum=1)
LOGIN_FAILURE_LIMIT_IP = env_int("LOGIN_FAILURE_LIMIT_IP", 20, minimum=1)
LOGIN_FAILURE_WINDOW_SECONDS = env_int("LOGIN_FAILURE_WINDOW_SECONDS", 15 * 60, minimum=60)
LOGIN_LOCKOUT_SECONDS = env_int("LOGIN_LOCKOUT_SECONDS", 15 * 60, minimum=60)

# Sessions: idle and absolute limits, browser-session cookies, host-locked cookie names in production.
SESSION_IDLE_TIMEOUT_SECONDS = env_int("SESSION_IDLE_TIMEOUT_SECONDS", 60 * 60, minimum=60)
SESSION_ABSOLUTE_TIMEOUT_SECONDS = env_int("SESSION_ABSOLUTE_TIMEOUT_SECONDS", 8 * 60 * 60, minimum=300)
SESSION_COOKIE_AGE = SESSION_ABSOLUTE_TIMEOUT_SECONDS
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
CSRF_COOKIE_HTTPONLY = True
PASSWORD_RESET_TIMEOUT = 60 * 60

# Request limits. Photos are capped at 10 MB by the photos app; allow multipart overhead on top.
MAX_REQUEST_BODY_BYTES = env_int("MAX_REQUEST_BODY_BYTES", 12 * 1024 * 1024, minimum=1024 * 1024)
DATA_UPLOAD_MAX_MEMORY_SIZE = 2_621_440
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000
DATA_UPLOAD_MAX_NUMBER_FILES = env_int("DATA_UPLOAD_MAX_NUMBER_FILES", 5, minimum=1)
FILE_UPLOAD_PERMISSIONS = 0o600
FILE_UPLOAD_DIRECTORY_PERMISSIONS = 0o700

# Security headers (CSP etc. are added by ops.middleware.SecurityHeadersMiddleware).
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
CONTENT_SECURITY_POLICY = os.getenv("DJANGO_CONTENT_SECURITY_POLICY") or (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'none'; form-action 'self'; "
    "frame-ancestors 'none'")
PERMISSIONS_POLICY = ("accelerometer=(), camera=(), geolocation=(), gyroscope=(), magnetometer=(), "
    "microphone=(), payment=(), usb=(), interest-cohort=()")
if not DEBUG:
    SECURE_HSTS_SECONDS = env_int("DJANGO_HSTS_SECONDS", 31_536_000)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("DJANGO_HSTS_INCLUDE_SUBDOMAINS", default=True)
    SECURE_HSTS_PRELOAD = False  # Preloading is a hard-to-reverse, domain-wide decision; opt in manually.
    SECURE_REDIRECT_EXEMPT = [r"^healthz$"]
    SESSION_COOKIE_NAME = "__Host-sessionid"
    CSRF_COOKIE_NAME = "__Host-csrftoken"
    SILENCED_SYSTEM_CHECKS = ["security.W021"]  # HSTS preload intentionally not enabled.

# Persistent storage, backups and maintenance mode.
_DATA_DIR = Path(DATABASES["default"]["NAME"]).parent
BACKUP_DIR = Path(os.getenv("BACKUP_DIR") or (_DATA_DIR / "backups" if os.getenv("DATABASE_PATH") else BASE_DIR / "backups"))
BACKUP_KEEP = env_int("BACKUP_KEEP", 7, minimum=1)
BACKUP_MAX_AGE_HOURS = env_int("BACKUP_MAX_AGE_HOURS", 26, minimum=1)
BACKUP_SCHEDULE_UTC_HOUR = env_int("BACKUP_SCHEDULE_UTC_HOUR", 7)
MAINTENANCE_FLAG_PATH = Path(os.getenv("MAINTENANCE_FLAG_PATH") or (_DATA_DIR / "MAINTENANCE"))

# Logging: stdout only, redacted, no request objects or query strings.
import sys  # noqa: E402
_LOG_LEVEL = "CRITICAL" if sys.argv[1:2] == ["test"] else os.getenv("DJANGO_LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"redact": {"()": "ops.logging.RedactSensitiveFilter"}},
    "formatters": {"redacted": {"()": "ops.logging.RedactingFormatter",
                                "format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "filters": ["redact"], "formatter": "redacted"}},
    "root": {"handlers": ["console"], "level": _LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": _LOG_LEVEL, "propagate": False},
        "django.server": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "ops": {"handlers": ["console"], "level": _LOG_LEVEL, "propagate": False},
    },
}

# Integrated release: real persistent measurements and local static assets.
SKETCHER_API_MODE = "measurements"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MIDDLEWARE.insert(MIDDLEWARE.index("django.middleware.security.SecurityMiddleware") + 1, "whitenoise.middleware.WhiteNoiseMiddleware")
