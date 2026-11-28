from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ops import backup


class Command(BaseCommand):
    help = "Create a verified backup of the SQLite database (online backup API) and private photographs."

    def add_arguments(self, parser):
        parser.add_argument("--dest", help="Backup directory (default: BACKUP_DIR).")
        parser.add_argument("--label", default="", help="Short label added to the backup name, e.g. pre-migrate.")
        parser.add_argument("--archive", action="store_true", help="Also write a .tar.gz copy for off-disk transfer.")
        parser.add_argument("--keep", type=int, default=None, help="Backups to retain (default: BACKUP_KEEP).")
        parser.add_argument("--no-prune", action="store_true", help="Do not delete old backups.")

    def handle(self, *args, **options):
        dest = options["dest"] or settings.BACKUP_DIR
        try:
            path = backup.create_backup(dest, db_path=backup.live_db_path(),
                                        private_root=settings.PRIVATE_FILES_ROOT, label=options["label"])
            errors, warnings, manifest = backup.verify_backup_dir(path)
            if errors:
                raise CommandError("New backup failed verification: " + "; ".join(errors))
            archive = backup.make_archive(path) if options["archive"] else None
        except backup.BackupError as exc:
            raise CommandError(str(exc)) from None
        for warning in warnings:
            self.stderr.write(self.style.WARNING(f"warning: {warning}"))
        self.stdout.write(self.style.SUCCESS(
            f"Backup verified: {path.name} ({len(manifest['files'])} files)"))
        if archive:
            self.stdout.write(f"Archive: {archive}")
        if not options["no_prune"]:
            keep = options["keep"] or settings.BACKUP_KEEP
            for name in backup.prune_backups(dest, keep, protect=[path]):
                self.stdout.write(f"Pruned old backup: {name}")
