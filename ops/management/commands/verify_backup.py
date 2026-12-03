from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ops import backup


class Command(BaseCommand):
    help = "Check a backup's manifest checksums, SQLite integrity, photo references and migration compatibility."

    def add_arguments(self, parser):
        parser.add_argument("path", nargs="?", help="Backup directory or .tar.gz (default: newest in BACKUP_DIR).")

    def handle(self, *args, **options):
        path = options["path"]
        if not path:
            found = backup.list_backups(settings.BACKUP_DIR)
            if not found:
                raise CommandError("No backups found in BACKUP_DIR.")
            path = found[0]
        try:
            errors, warnings, manifest = backup.verify_backup(path)
        except backup.BackupError as exc:
            raise CommandError(str(exc)) from None
        for warning in warnings:
            self.stderr.write(self.style.WARNING(f"warning: {warning}"))
        if errors:
            for error in errors:
                self.stderr.write(self.style.ERROR(f"error: {error}"))
            raise CommandError(f"Backup {path} is NOT usable ({len(errors)} problem(s)).")
        self.stdout.write(self.style.SUCCESS(
            f"Backup OK: {path} created {manifest['created_at']}, {len(manifest['files'])} files verified."))
