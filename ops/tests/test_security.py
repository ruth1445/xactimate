"""Security regression tests: authentication, rate limiting, sessions, headers, request limits,
health check, maintenance mode and Cloudflare Access validation."""
import io
import json
import logging
import re
import tempfile
import time
import uuid
from datetime import timedelta
from pathlib import Path
from unittest import mock

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import URLPattern, URLResolver, Resolver404, get_resolver, resolve, reverse
from django.utils import timezone

from estimates.models import Project
from ops.logging import RedactingFormatter, RedactSensitiveFilter, redact
from ops.models import LoginThrottle

from .helpers import PASSWORD

LOGIN = "/login/"


def _iter_paths(resolver, prefix=""):
    for entry in resolver.url_patterns:
        pattern = prefix + str(entry.pattern).lstrip("^").rstrip("$")
        if isinstance(entry, URLResolver):
            yield from _iter_paths(entry, pattern)
        elif isinstance(entry, URLPattern):
            yield pattern


def _concrete(pattern):
    replacements = {"int": "1", "slug": "x", "str": "x", "path": "x", "uuid": str(uuid.UUID(int=1))}
    return "/" + re.sub(r"<(?:(\w+):)?\w+>", lambda m: replacements.get(m.group(1) or "str", "x"), pattern)


class AuthenticationSurfaceTests(TestCase):
    def test_every_route_requires_login(self):
        """Covers routes added by any phase: anonymous users get a login redirect or 405, never content."""
        public = {"/login/"}
        checked = 0
        for pattern in _iter_paths(get_resolver()):
            path = _concrete(pattern)
            if path in public or "(" in pattern:
                continue
            for method in ("get", "post"):
                response = getattr(self.client, method)(path)
                checked += 1
                if response.status_code == 405:
                    continue
                if path.endswith("/measurements/api/") and response.status_code == 401:
                    continue
                self.assertEqual(response.status_code, 302, f"{method.upper()} {path} -> {response.status_code}")
                self.assertTrue(response["Location"].startswith(reverse("login")), f"{path} redirected elsewhere")
        self.assertGreater(checked, 20)

    def test_no_public_registration_reset_or_admin_routes(self):
        for path in ["/register/", "/signup/", "/accounts/signup/", "/accounts/register/", "/admin/",
                     "/password_reset/", "/accounts/password_reset/", "/password-reset/", "/accounts/login/"]:
            with self.assertRaises(Resolver404, msg=path):
                resolve(path)
        self.assertNotIn("django.contrib.admin", settings.INSTALLED_APPS)

    def test_no_default_credentials_shipped(self):
        self.assertEqual(get_user_model().objects.count(), 0, "migrations must not create users")
        fixtures = [p for p in Path(settings.BASE_DIR).glob("*/fixtures/*") if ".venv" not in p.parts]
        self.assertEqual(fixtures, [])

    def test_logout_requires_post(self):
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)

    def test_password_policy(self):
        validators = [v["NAME"].rsplit(".", 1)[-1] for v in settings.AUTH_PASSWORD_VALIDATORS]
        self.assertIn("CommonPasswordValidator", validators)
        minimum = [v for v in settings.AUTH_PASSWORD_VALIDATORS if v["NAME"].endswith("MinimumLengthValidator")]
        self.assertGreaterEqual(minimum[0]["OPTIONS"]["min_length"], 12)


@override_settings(LOGIN_FAILURE_LIMIT_USER=5, LOGIN_FAILURE_LIMIT_IP=20, TRUSTED_PROXY_COUNT=0)
class LoginRateLimitTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("owner", password=PASSWORD)

    def attempt(self, password="wrong-password", username="owner", **extra):
        return self.client.post(LOGIN, {"username": username, "password": password}, **extra)

    def test_lockout_after_repeated_failures_blocks_even_correct_password(self):
        for _ in range(5):
            self.assertEqual(self.attempt().status_code, 200)
        response = self.attempt(password=PASSWORD)
        self.assertEqual(response.status_code, 429)
        self.assertTrue(int(response["Retry-After"]) > 0)
        self.assertNotContains(response, "owner", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_username_lock_applies_from_any_address(self):
        for i in range(5):
            self.attempt(REMOTE_ADDR=f"198.51.100.{i}")
        self.assertEqual(self.attempt(password=PASSWORD, REMOTE_ADDR="203.0.113.9").status_code, 429)

    @override_settings(LOGIN_FAILURE_LIMIT_IP=3)
    def test_address_lock_across_usernames(self):
        for name in ("a", "b", "c"):
            self.attempt(username=name)
        self.assertEqual(self.attempt(password=PASSWORD).status_code, 429)

    @override_settings(LOGIN_FAILURE_LIMIT_IP=3, TRUSTED_PROXY_COUNT=1)
    def test_forged_forwarded_for_does_not_evade_address_lock(self):
        for i in range(3):
            self.attempt(username=f"u{i}", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}, 203.0.113.7")
        response = self.attempt(password=PASSWORD, HTTP_X_FORWARDED_FOR="10.9.9.9, 203.0.113.7")
        self.assertEqual(response.status_code, 429)

    def test_success_resets_counter(self):
        for _ in range(4):
            self.attempt()
        self.assertEqual(self.attempt(password=PASSWORD).status_code, 302)
        self.client.logout()
        for _ in range(4):
            self.assertEqual(self.attempt().status_code, 200)

    def test_lock_expires(self):
        for _ in range(5):
            self.attempt()
        LoginThrottle.objects.update(locked_until=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.attempt(password=PASSWORD).status_code, 302)

    def test_throttle_rows_store_no_raw_identifiers(self):
        self.attempt(REMOTE_ADDR="203.0.113.50")
        for row in LoginThrottle.objects.all():
            self.assertNotIn("owner", row.key)
            self.assertNotIn("203.0.113.50", row.key)

    def test_failure_log_contains_no_username(self):
        with self.assertLogs("ops.auth", level="WARNING") as logs:
            self.attempt(username="victim.name@example.com")
        self.assertNotIn("victim", "\n".join(logs.output))


class SessionSecurityTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("owner", password=PASSWORD)

    def login(self):
        before = self.client.cookies.get(settings.SESSION_COOKIE_NAME)
        response = self.client.post(LOGIN, {"username": "owner", "password": PASSWORD})
        self.assertEqual(response.status_code, 302)
        return before

    def test_session_rotated_on_login(self):
        session = self.client.session
        session["probe"] = 1
        session.save()
        old_key = session.session_key
        self.assertTrue(old_key)
        self.login()
        self.assertNotEqual(self.client.session.session_key, old_key)

    def _age_session(self, key, seconds):
        session = self.client.session
        session[key] = int(time.time()) - seconds
        session.save()

    def test_idle_timeout_signs_out(self):
        self.login()
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)
        self._age_session("_ops_last_activity", settings.SESSION_IDLE_TIMEOUT_SECONDS + 5)
        response = self.client.get(reverse("dashboard"))
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response["Location"].startswith(reverse("login")))

    def test_absolute_timeout_signs_out(self):
        self.login()
        self._age_session("_ops_auth_started", settings.SESSION_ABSOLUTE_TIMEOUT_SECONDS + 5)
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 302)

    def test_cookie_flags(self):
        self.login()
        cookie = self.client.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)
        self.assertLessEqual(settings.SESSION_COOKIE_AGE, 8 * 60 * 60)


class HeaderAndLimitTests(TestCase):
    def test_security_headers_on_pages(self):
        response = self.client.get(LOGIN)
        csp = response["Content-Security-Policy"]
        for directive in ("default-src 'self'", "script-src 'self'", "object-src 'none'",
                          "frame-ancestors 'none'", "base-uri 'none'", "form-action 'self'"):
            self.assertIn(directive, csp)
        self.assertNotIn("unsafe-eval", csp)
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertEqual(response["X-Content-Type-Options"], "nosniff")
        self.assertEqual(response["Referrer-Policy"], "same-origin")
        self.assertEqual(response["Cross-Origin-Opener-Policy"], "same-origin")
        self.assertIn("camera=()", response["Permissions-Policy"])
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("noindex", response["X-Robots-Tag"])

    def test_oversized_body_rejected_before_parsing(self):
        response = self.client.generic("POST", LOGIN, b"x", CONTENT_LENGTH=str(settings.MAX_REQUEST_BODY_BYTES + 1))
        self.assertEqual(response.status_code, 413)

    def test_invalid_and_unsized_bodies_rejected(self):
        self.assertEqual(self.client.generic("POST", LOGIN, b"x", CONTENT_LENGTH="abc").status_code, 400)
        self.assertEqual(self.client.generic("POST", LOGIN, b"x", CONTENT_LENGTH="-5").status_code, 400)
        self.assertEqual(self.client.generic("POST", LOGIN, b"", HTTP_TRANSFER_ENCODING="chunked").status_code, 411)

    def test_upload_limits_configured(self):
        self.assertGreaterEqual(settings.MAX_REQUEST_BODY_BYTES, 10 * 1024 * 1024)  # photos app allows 10 MB
        self.assertLessEqual(settings.MAX_REQUEST_BODY_BYTES, 16 * 1024 * 1024)
        self.assertLessEqual(settings.DATA_UPLOAD_MAX_NUMBER_FILES, 5)
        self.assertEqual(settings.FILE_UPLOAD_PERMISSIONS, 0o600)


class HealthCheckTests(TestCase):
    def test_health_ok_and_exposes_only_status(self):
        owner = get_user_model().objects.create_user("owner", password=PASSWORD)
        Project.objects.create(owner=owner, title="Secret Customer Residence", customer="Jane Fictional")
        response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content), {"status": "ok"})
        self.assertNotIn(b"Secret", response.content)
        self.assertNotIn("Set-Cookie", response.headers)
        self.assertIn("no-store", response["Cache-Control"])

    def test_health_works_with_unknown_host_but_pages_do_not(self):
        self.assertEqual(self.client.get("/healthz", HTTP_HOST="10.0.0.5:10000").status_code, 200)
        self.assertEqual(self.client.get(LOGIN, HTTP_HOST="evil.example").status_code, 400)

    def test_health_rejects_writes(self):
        self.assertEqual(self.client.post("/healthz").status_code, 405)

    def test_health_reports_failure_without_detail(self):
        with mock.patch("ops.middleware.connection") as conn:
            conn.cursor.side_effect = Exception("database is locked: /var/data/db.sqlite3")
            with self.assertLogs("ops.security", level="ERROR"):
                response = self.client.get("/healthz")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(json.loads(response.content), {"status": "unavailable"})

    def test_maintenance_mode(self):
        with tempfile.TemporaryDirectory() as tmp:
            flag = Path(tmp) / "MAINTENANCE"
            flag.write_text("x")
            with override_settings(MAINTENANCE_FLAG_PATH=flag):
                self.assertEqual(self.client.get(LOGIN).status_code, 503)
                self.assertEqual(self.client.get("/healthz").status_code, 200)


def _keypair():
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption())
    return pem, key.public_key()


PRIVATE_PEM, PUBLIC_KEY = _keypair()
OTHER_PEM, _ = _keypair()
TEAM, AUD, EMAIL = "myteam.cloudflareaccess.com", "a1" * 32, "owner@example.com"


def token(pem=PRIVATE_PEM, algorithm="RS256", **overrides):
    now = int(time.time())
    claims = {"aud": [AUD], "email": EMAIL, "exp": now + 300, "iat": now, "nbf": now,
              "iss": f"https://{TEAM}", "sub": "abc", "type": "app"}
    claims.update(overrides)
    claims = {k: v for k, v in claims.items() if v is not None}
    return jwt.encode(claims, pem, algorithm=algorithm, headers={"kid": "k1"})


@override_settings(CF_ACCESS_ENABLED=True, CF_ACCESS_TEAM_DOMAIN=TEAM, CF_ACCESS_AUD=AUD,
                   CF_ACCESS_ALLOWED_EMAILS=[EMAIL])
class CloudflareAccessTests(TestCase):
    def setUp(self):
        patcher = mock.patch("ops.cloudflare.signing_key_for", return_value=PUBLIC_KEY)
        self.key_lookup = patcher.start()
        self.addCleanup(patcher.stop)

    def get(self, assertion=None, path=LOGIN, **extra):
        if assertion is not None:
            extra["HTTP_CF_ACCESS_JWT_ASSERTION"] = assertion
        return self.client.get(path, **extra)

    def test_valid_token_allowed(self):
        self.assertEqual(self.get(token()).status_code, 200)

    def test_email_match_is_case_insensitive(self):
        self.assertEqual(self.get(token(email="Owner@Example.com")).status_code, 200)

    def test_direct_origin_request_without_token_denied(self):
        self.assertEqual(self.get().status_code, 403)
        self.assertEqual(self.get(path=reverse("dashboard")).status_code, 403)
        self.assertEqual(self.client.post(LOGIN, {"username": "x", "password": "y"}).status_code, 403)

    def test_invalid_tokens_denied(self):
        cases = {
            "garbage": "not-a-jwt",
            "expired": token(exp=int(time.time()) - 600, iat=int(time.time()) - 900),
            "wrong audience": token(aud=["b" * 64]),
            "wrong issuer": token(iss="https://other.cloudflareaccess.com"),
            "other identity": token(email="intruder@example.com"),
            "no identity (service token)": token(email=None),
            "wrong signing key": token(pem=OTHER_PEM),
            "missing exp": token(exp=None),
        }
        for label, value in cases.items():
            with self.subTest(label):
                self.assertEqual(self.get(value).status_code, 403)

    def test_algorithm_confusion_and_none_rejected(self):
        unsigned = jwt.encode({"aud": AUD, "email": EMAIL, "iss": f"https://{TEAM}",
                               "exp": int(time.time()) + 60, "iat": int(time.time())}, None, algorithm="none")
        self.assertEqual(self.get(unsigned).status_code, 403)
        hs = jwt.encode({"aud": AUD, "email": EMAIL}, "shared-secret-value-long-enough-32b!", algorithm="HS256")
        self.assertEqual(self.get(hs).status_code, 403)

    def test_key_fetch_failure_fails_closed(self):
        self.key_lookup.side_effect = jwt.PyJWKClientError("unreachable")
        self.assertEqual(self.get(token()).status_code, 403)

    def test_forged_cloudflare_headers_alone_are_not_enough(self):
        response = self.get(HTTP_CF_CONNECTING_IP="203.0.113.1", HTTP_CF_ACCESS_AUTHENTICATED_USER_EMAIL=EMAIL)
        self.assertEqual(response.status_code, 403)

    def test_health_exempt(self):
        self.assertEqual(self.get(path="/healthz").status_code, 200)

    def test_denial_log_has_no_token_or_identity(self):
        bad = token(email="intruder@example.com")
        with self.assertLogs("ops.security", level="WARNING") as logs:
            self.get(bad)
        output = "\n".join(logs.output)
        self.assertNotIn(bad, output)
        self.assertNotIn("intruder", output)
        self.assertIn("identity-not-allowed", output)

    def test_still_requires_django_login(self):
        response = self.get(token(), path=reverse("dashboard"))
        self.assertEqual(response.status_code, 302)


class LoggingRedactionTests(TestCase):
    def capture(self, message, *args, exc=None, **extra):
        stream = io.StringIO()
        handler = logging.StreamHandler(stream)
        handler.addFilter(RedactSensitiveFilter())
        handler.setFormatter(RedactingFormatter("%(levelname)s %(message)s"))
        logger = logging.getLogger(f"ops.test.{uuid.uuid4().hex}")
        logger.addHandler(handler)
        logger.propagate = False
        logger.setLevel(logging.DEBUG)
        if exc:
            try:
                raise exc
            except Exception:
                logger.exception(message, *args, extra=extra)
        else:
            logger.warning(message, *args, extra=extra)
        return stream.getvalue()

    def test_query_strings_emails_tokens_and_cookies_redacted(self):
        out = self.capture("Not Found: %s", "/projects/1/?q=Jane+Doe+CLM-4471", request=object())
        self.assertNotIn("Jane", out)
        self.assertIn("/projects/1/?[redacted]", out)
        self.assertNotIn("a@b.com", self.capture("user a@b.com"))
        self.assertNotIn("eyJhbGciOiJSUzI1NiJ9.eyJlbWFpbCI6Im8ifQ.sig", self.capture(
            "jwt eyJhbGciOiJSUzI1NiJ9.eyJlbWFpbCI6Im8ifQ.sig"))
        self.assertNotIn("abc123", self.capture("Cookie: __Host-sessionid=abc123"))
        self.assertNotIn("hunter2", self.capture("password=hunter2"))

    def test_exception_text_redacted(self):
        out = self.capture("boom", exc=ValueError("customer jane@example.com claim"))
        self.assertIn("Traceback", out)
        self.assertNotIn("jane@example.com", out)

    def test_redaction_is_wired_into_logging_config(self):
        for name in ("django", "django.request", "ops"):
            logger = logging.getLogger(name)
            while not logger.handlers and logger.parent:
                logger = logger.parent
            self.assertTrue(logger.handlers, name)
            for handler in logger.handlers:
                self.assertTrue(any(isinstance(f, RedactSensitiveFilter) for f in handler.filters), name)
                self.assertIsInstance(handler.formatter, RedactingFormatter)

    def test_redact_keeps_plain_paths(self):
        self.assertEqual(redact("GET /projects/12/pdf/ 200"), "GET /projects/12/pdf/ 200")
