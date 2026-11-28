import os
from datetime import datetime, timezone

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core import checks
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor

from ops import backup

# Credentials that must never be in use (documentation examples, test fixtures and common defaults).
DEFAULT_PASSWORDS = ["admin", "password", "changeme", "estimate-desk", "estimatedesk", "Password123!",
                     "Test-only-123456", "Fictional-pass-123", "admin123456789", "password1234"]
GENERIC_USERNAMES = {"admin", "administrator", "root", "test", "demo", "user", "guest"}


class Command(BaseCommand):
    help = "Release-readiness checks for the running configuration, database, storage and backups."

    def add_arguments(self, parser):
        parser.add_argument("--verify-latest", action="store_true", help="Also fully verify the newest backup.")

    def handle(self, *args, **options):
        self.results = []
        self._settings()
        self._deploy_checks()
        self._database()
        self._storage_and_backups(options["verify_latest"])
        failures = 0
        for level, message in self.results:
            style = {"PASS": self.style.SUCCESS, "WARN": self.style.WARNING, "FAIL": self.style.ERROR}[level]
            self.stdout.write(style(f"[{level}] {message}"))
            failures += level == "FAIL"
        if failures:
            raise CommandError(f"{failures} release check(s) failed.")
        self.stdout.write(self.style.SUCCESS("No failing checks. Review any WARN lines before release."))

    def add(self, ok, message, warn_only=False):
        self.results.append(("PASS" if ok else "WARN" if warn_only else "FAIL", message))

    def _settings(self):
        self.add(not settings.DEBUG, "DEBUG is off")
        self.add(settings.SESSION_COOKIE_SECURE and settings.CSRF_COOKIE_SECURE, "Session and CSRF cookies are Secure")
        self.add(settings.SECURE_SSL_REDIRECT, "HTTP requests redirect to HTTPS")
        self.add(settings.SECURE_HSTS_SECONDS >= 31_536_000, "HSTS max-age is at least one year", warn_only=True)
        self.add(settings.CF_ACCESS_ENABLED, "Cloudflare Access identity validation is enforced at the origin",
                 warn_only=True)
        render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
        self.add(not render_host or render_host not in settings.ALLOWED_HOSTS or settings.CF_ACCESS_ENABLED,
                 "The onrender.com hostname cannot bypass the gateway", warn_only=True)

    def _deploy_checks(self):
        messages = [m for m in checks.run_checks(include_deployment_checks=True) if m.level >= checks.WARNING and not m.is_silenced()]
        self.add(not messages, "Django deployment checks clean" if not messages else
                 "Django deployment checks: " + ", ".join(sorted({m.id or "?" for m in messages})))

    def _database(self):
        executor = MigrationExecutor(connection)
        pending = executor.migration_plan(executor.loader.graph.leaf_nodes())
        self.add(not pending, "All migrations applied" if not pending else f"{len(pending)} migration(s) pending")
        if pending:
            return
        users = list(get_user_model().objects.filter(is_active=True))
        self.add(len(users) == 1, f"Exactly one active user account (found {len(users)})")
        for user in users:
            name = user.get_username().lower()
            self.add(name not in GENERIC_USERNAMES, "Owner username is not a generic default", warn_only=True)
            self.add(user.has_usable_password() and not any(user.check_password(p) for p in DEFAULT_PASSWORDS),
                     "Owner password is not a known default/example password")

    def _storage_and_backups(self, verify_latest):
        db_path = settings.DATABASES["default"]["NAME"]
        self.add(os.path.isabs(db_path) and os.path.isfile(db_path), "Database file exists at an absolute path")
        root = settings.PRIVATE_FILES_ROOT
        self.add(root.is_dir() and os.access(root, os.W_OK), "Private photo directory exists and is writable",
                 warn_only=not root.exists())
        if root.is_dir():
            self.add(root.stat().st_mode & 0o077 == 0, "Private photo directory is not group/world accessible",
                     warn_only=True)
        found = backup.list_backups(settings.BACKUP_DIR)
        if not found:
            self.add(False, f"At least one backup exists in {settings.BACKUP_DIR}")
            return
        age = (datetime.now(timezone.utc) - backup.backup_created_at(found[0])).total_seconds() / 3600
        self.add(age <= settings.BACKUP_MAX_AGE_HOURS,
                 f"Newest backup is {age:.1f} h old (limit {settings.BACKUP_MAX_AGE_HOURS} h)")
        if verify_latest:
            errors, _, _ = backup.verify_backup(found[0])
            self.add(not errors, f"Newest backup {found[0].name} verifies" +
                     ("" if not errors else f": {errors[0]}"))
