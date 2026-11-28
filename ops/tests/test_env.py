"""Production environment validation (settings refuse to start when misconfigured)."""
import json
import tempfile

from django.test import SimpleTestCase

from ops.env import validate_production

from .helpers import GOOD_SECRET, production_env, run_django


def good(**overrides):
    env = {
        "DJANGO_SECRET_KEY": GOOD_SECRET,
        "DJANGO_ALLOWED_HOSTS": "estimates.example.com",
        "DJANGO_CSRF_TRUSTED_ORIGINS": "https://estimates.example.com",
        "DATABASE_PATH": "/var/data/db.sqlite3",
        "RENDER": "true",
    }
    env.update(overrides)
    return {k: v for k, v in env.items() if v is not None}


class ValidateProductionTests(SimpleTestCase):
    def test_good_environment_passes(self):
        self.assertEqual(validate_production(good()), [])

    def test_good_cloudflare_environment_passes(self):
        env = good(CF_ACCESS_ENABLED="1", CF_ACCESS_TEAM_DOMAIN="myteam.cloudflareaccess.com",
                   CF_ACCESS_AUD="a" * 64, CF_ACCESS_ALLOWED_EMAILS="owner@example.com")
        self.assertEqual(validate_production(env), [])

    def assertRejected(self, fragment, **overrides):
        errors = validate_production(good(**overrides))
        self.assertTrue(any(fragment in e for e in errors), f"{fragment!r} not in {errors}")

    def test_secret_key(self):
        self.assertRejected("DJANGO_SECRET_KEY", DJANGO_SECRET_KEY=None)
        self.assertRejected("at least 50", DJANGO_SECRET_KEY="short")
        self.assertRejected("at least 50", DJANGO_SECRET_KEY="a" * 80)
        self.assertRejected("placeholder", DJANGO_SECRET_KEY="django-insecure-" + "abcdefghijklmnopqrstuvwxyz0123456789")
        self.assertRejected("placeholder", DJANGO_SECRET_KEY="development-only-not-for-deployment-0123456789abcdefgh")

    def test_hosts_and_origins(self):
        self.assertRejected("DJANGO_ALLOWED_HOSTS", DJANGO_ALLOWED_HOSTS=None)
        self.assertRejected("bare host name", DJANGO_ALLOWED_HOSTS="*")
        self.assertRejected("bare host name", DJANGO_ALLOWED_HOSTS="https://estimates.example.com")
        self.assertRejected("DJANGO_CSRF_TRUSTED_ORIGINS", DJANGO_CSRF_TRUSTED_ORIGINS=None)
        self.assertRejected("exact https://", DJANGO_CSRF_TRUSTED_ORIGINS="http://estimates.example.com")
        self.assertRejected("exact https://", DJANGO_CSRF_TRUSTED_ORIGINS="https://*.example.com")

    def test_paths_on_persistent_disk(self):
        self.assertRejected("DATABASE_PATH is required", DATABASE_PATH=None)
        self.assertRejected("absolute", DATABASE_PATH="db.sqlite3")
        self.assertRejected("persistent disk", DATABASE_PATH="/opt/render/project/src/db.sqlite3")
        self.assertRejected("persistent disk", PRIVATE_FILES_PATH="/tmp/private")
        self.assertRejected("contain one another", PRIVATE_FILES_PATH="/var/data/private",
                            BACKUP_DIR="/var/data/private/backups")

    def test_debug_on_render_rejected(self):
        self.assertRejected("DJANGO_DEBUG", DJANGO_DEBUG="1")

    def test_cloudflare_settings_required_when_enabled(self):
        self.assertRejected("CF_ACCESS_TEAM_DOMAIN", CF_ACCESS_ENABLED="1", CF_ACCESS_AUD="a" * 64,
                            CF_ACCESS_ALLOWED_EMAILS="owner@example.com", CF_ACCESS_TEAM_DOMAIN="evil.com")
        self.assertRejected("CF_ACCESS_AUD", CF_ACCESS_ENABLED="1", CF_ACCESS_TEAM_DOMAIN="t.cloudflareaccess.com",
                            CF_ACCESS_ALLOWED_EMAILS="owner@example.com")
        self.assertRejected("CF_ACCESS_ALLOWED_EMAILS", CF_ACCESS_ENABLED="1",
                            CF_ACCESS_TEAM_DOMAIN="t.cloudflareaccess.com", CF_ACCESS_AUD="a" * 64)
        self.assertRejected("DJANGO_REQUIRE_CF_ACCESS", DJANGO_REQUIRE_CF_ACCESS="1")

    def test_numeric_settings(self):
        self.assertRejected("integer", LOGIN_FAILURE_LIMIT_USER="five")


class ProductionSettingsProcessTests(SimpleTestCase):
    """Import settings in a fresh process exactly as production would."""

    def test_secure_settings_in_production(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_django(production_env(tmp), code=(
                "from django.conf import settings as s; import json; print(json.dumps({"
                "'debug': s.DEBUG, 'session_secure': s.SESSION_COOKIE_SECURE, 'csrf_secure': s.CSRF_COOKIE_SECURE,"
                "'session_name': s.SESSION_COOKIE_NAME, 'csrf_name': s.CSRF_COOKIE_NAME,"
                "'httponly': s.SESSION_COOKIE_HTTPONLY, 'ssl_redirect': s.SECURE_SSL_REDIRECT,"
                "'hsts': s.SECURE_HSTS_SECONDS, 'browser_close': s.SESSION_EXPIRE_AT_BROWSER_CLOSE,"
                "'hosts': s.ALLOWED_HOSTS, 'apps': s.INSTALLED_APPS}))"))
            self.assertEqual(result.returncode, 0, result.stderr)
            values = json.loads(result.stdout.strip().splitlines()[-1])
        self.assertFalse(values["debug"])
        self.assertTrue(values["session_secure"] and values["csrf_secure"] and values["httponly"])
        self.assertEqual(values["session_name"], "__Host-sessionid")
        self.assertEqual(values["csrf_name"], "__Host-csrftoken")
        self.assertTrue(values["ssl_redirect"])
        self.assertGreaterEqual(values["hsts"], 31_536_000)
        self.assertTrue(values["browser_close"])
        self.assertEqual(values["hosts"], ["estimates.example.com"])
        for app in ["estimates", "photos", "revisions", "work_templates", "ops"]:
            self.assertIn(app, values["apps"])

    def test_missing_secret_refuses_to_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_django(production_env(tmp, DJANGO_SECRET_KEY=None), code="pass")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DJANGO_SECRET_KEY", result.stderr)

    def test_weak_configuration_refuses_to_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_django(production_env(tmp, DJANGO_ALLOWED_HOSTS="*"), code="pass")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unsafe environment configuration", result.stderr)

    def test_debug_on_render_refuses_to_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_django(production_env(tmp, DJANGO_DEBUG="1", RENDER="true"), code="pass")
        self.assertNotEqual(result.returncode, 0)

    def test_render_hostname_dropped_when_access_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = production_env(tmp, RENDER_EXTERNAL_HOSTNAME="estimate-desk.onrender.com", CF_ACCESS_ENABLED="1",
                                 CF_ACCESS_TEAM_DOMAIN="t.cloudflareaccess.com", CF_ACCESS_AUD="a" * 64,
                                 CF_ACCESS_ALLOWED_EMAILS="owner@example.com")
            result = run_django(env, code="from django.conf import settings; print(settings.ALLOWED_HOSTS)")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("onrender.com", result.stdout)

    def test_django_deployment_checks_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = run_django(production_env(tmp), args=["check", "--deploy", "--fail-level", "WARNING"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
