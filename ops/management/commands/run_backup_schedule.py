import logging
import time
from datetime import datetime, timedelta, timezone

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

log = logging.getLogger("ops.backup")


def seconds_until(hour, now=None):
    now = now or datetime.now(timezone.utc)
    target = now.replace(hour=hour, minute=0, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


class Command(BaseCommand):
    help = "Long-running loop that runs backup_data once a day at BACKUP_SCHEDULE_UTC_HOUR (UTC)."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Run one backup immediately and exit.")

    def handle(self, *args, **options):
        if options["once"]:
            call_command("backup_data")
            return
        hour = settings.BACKUP_SCHEDULE_UTC_HOUR % 24
        log.info("Backup schedule started: daily at %02d:00 UTC", hour)
        while True:
            time.sleep(seconds_until(hour))
            try:
                call_command("backup_data")
                log.info("Scheduled backup completed")
            except Exception:  # noqa: BLE001 - keep the schedule alive; failure is visible in logs/checks
                log.exception("Scheduled backup FAILED")
                time.sleep(60)
