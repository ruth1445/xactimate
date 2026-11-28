from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ops import backup


class Command(BaseCommand):
    help = ("Restore the database and photographs from a backup. Dry run by default; --apply with "
            "--confirm <backup name> performs it after taking a verified safety backup.")

    def add_arguments(self, parser):
        parser.add_argument("path", help="Backup directory or .tar.gz archive.")
        parser.add_argument("--apply", action="store_true", help="Actually restore (otherwise verify and report).")
        parser.add_argument("--confirm", default="", help="Must equal the backup's file/directory name.")

    def handle(self, *args, **options):
        path = Path(options["path"])
        try:
            errors, warnings, manifest = backup.verify_backup(path)
        except backup.BackupError as exc:
            raise CommandError(str(exc)) from None
        for warning in warnings:
            self.stderr.write(self.style.WARNING(f"warning: {warning}"))
        if errors:
            raise CommandError("Refusing to restore; backup failed verification: " + "; ".join(errors[:5]))
        db_path = backup.live_db_path()
        self.stdout.write(f"Backup {path.name} created {manifest['created_at']} verified.")
        self.stdout.write(f"Would replace database {db_path} and photographs in {settings.PRIVATE_FILES_ROOT}.")
        self.stdout.write(f"A safety backup of the current state will be written to {settings.BACKUP_DIR}.")
        if not options["apply"]:
            self.stdout.write(self.style.WARNING(
                f"Dry run only. To restore: restore_backup {path} --apply --confirm {path.name}"))
            return
        if options["confirm"] != path.name:
            raise CommandError(f"--confirm must be exactly {path.name!r}.")
        try:
            result = backup.restore_backup(path, db_path=db_path, private_root=settings.PRIVATE_FILES_ROOT,
                                           safety_dest=settings.BACKUP_DIR, flag_path=settings.MAINTENANCE_FLAG_PATH)
        except backup.BackupError as exc:
            raise CommandError(str(exc)) from None
        self.stdout.write(self.style.SUCCESS(f"Restored backup from {result['restored_from']}."))
        if result["safety_backup"]:
            self.stdout.write(f"Previous state saved as {result['safety_backup']}.")
        self.stdout.write("Next: python manage.py migrate --noinput, then sign in and spot-check projects and photos.")
