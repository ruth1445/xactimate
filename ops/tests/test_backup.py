"""Backup, integrity verification and restore regression tests (fictional data only)."""
import io
import json
import os
import sqlite3
import stat
import tarfile
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import CommandError, call_command
from django.db import connection
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings

from estimates.models import Project
from ops import backup
from ops.management.commands.run_backup_schedule import seconds_until
from photos.models import ProjectPhoto

from .helpers import PASSWORD


class BackupFixture(TransactionTestCase):
    """Builds a real SQLite file with the full schema, one project and one photograph."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ed-backup-test-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(self.tmp, ignore_errors=True))
        self.private = self.tmp / "private"
        self.dest = self.tmp / "backups"
        self.db = self.tmp / "db.sqlite3"
        owner = get_user_model().objects.create_user("owner", password=PASSWORD)
        project = Project.objects.create(owner=owner, title="Fictional Lane")
        self.photo_names = [f"photos/{project.pk}/aaa.jpg", f"photos/{project.pk}/aaa_thumb.jpg"]
        for name in self.photo_names:
            (self.private / name).parent.mkdir(parents=True, exist_ok=True)
            (self.private / name).write_bytes(b"\xff\xd8fictional-image-" + name.encode())
        ProjectPhoto.objects.create(project=project, image=self.photo_names[0], thumbnail=self.photo_names[1],
                                    content_type="image/jpeg")
        self.snapshot_test_db(self.db)

    def snapshot_test_db(self, target):
        connection.ensure_connection()
        with closing(sqlite3.connect(target)) as dst:
            connection.connection.backup(dst)

    def make(self, **kwargs):
        return backup.create_backup(self.dest, db_path=self.db, private_root=self.private, **kwargs)

    def titles(self, db_path):
        with closing(sqlite3.connect(db_path)) as conn:
            return [r[0] for r in conn.execute("SELECT title FROM estimates_project")]


class CreateAndVerifyTests(BackupFixture):
    def test_backup_contains_database_and_photos_and_verifies(self):
        path = self.make()
        self.assertTrue(path.name.startswith(backup.PREFIX))
        manifest = json.loads((path / "manifest.json").read_text())
        self.assertIn("db.sqlite3", manifest["files"])
        for name in self.photo_names:
            self.assertIn(f"private/{name}", manifest["files"])
        self.assertEqual(manifest["photo_file_references"], 2)
        self.assertEqual(manifest["missing_photo_files"], [])
        self.assertIn("ops", manifest["migrations"])
        self.assertEqual(self.titles(path / "db.sqlite3"), ["Fictional Lane"])
        self.assertEqual(backup.verify_backup(path)[0], [])
        self.assertEqual(list(self.dest.glob(".*partial")), [])

    def test_backup_files_are_private(self):
        path = self.make()
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o700)
        for item in path.rglob("*"):
            expected = 0o700 if item.is_dir() else 0o600
            self.assertEqual(stat.S_IMODE(item.stat().st_mode), expected, item)

    def test_tampering_detected(self):
        cases = {
            "photo changed": lambda p: (p / "private" / self.photo_names[0]).write_bytes(b"changed"),
            "photo deleted": lambda p: (p / "private" / self.photo_names[1]).unlink(),
            "extra file": lambda p: (p / "private" / "planted.jpg").write_bytes(b"x"),
            "database changed": lambda p: self._flip_byte(p / "db.sqlite3"),
            "manifest missing": lambda p: (p / "manifest.json").unlink(),
        }
        for label, tamper in cases.items():
            with self.subTest(label):
                path = self.make(label=label.replace(" ", "-"))
                tamper(path)
                self.assertNotEqual(backup.verify_backup(path)[0], [], label)

    def test_manifest_path_traversal_rejected(self):
        path = self.make()
        manifest = json.loads((path / "manifest.json").read_text())
        manifest["files"]["../outside"] = {"sha256": "0" * 64, "size": 1}
        (path / "manifest.json").write_text(json.dumps(manifest))
        errors = backup.verify_backup(path)[0]
        self.assertTrue(any("unsafe path" in e for e in errors))

    def _flip_byte(self, path):
        data = bytearray(path.read_bytes())
        data[len(data) // 2] ^= 0xFF
        path.write_bytes(bytes(data))

    def test_missing_referenced_photo_is_reported(self):
        (self.private / self.photo_names[0]).unlink()
        path = self.make()
        manifest = json.loads((path / "manifest.json").read_text())
        self.assertEqual(manifest["missing_photo_files"], [self.photo_names[0]])
        errors, warnings, _ = backup.verify_backup(path)
        self.assertEqual(errors, [])
        self.assertTrue(any("not in the backup" in w for w in warnings))

    def test_archive_round_trip(self):
        archive = backup.make_archive(self.make())
        self.assertEqual(stat.S_IMODE(archive.stat().st_mode), 0o600)
        self.assertEqual(backup.verify_backup(archive)[0], [])

    def test_malicious_archive_rejected(self):
        evil = self.tmp / "estimate-desk-20260101T000000Z.tar.gz"
        with tarfile.open(evil, "w:gz") as tar:
            info = tarfile.TarInfo("../escape.txt")
            info.size = 3
            tar.addfile(info, io.BytesIO(b"bad"))
        with self.assertRaises(backup.BackupError):
            backup.verify_backup(evil)
        self.assertFalse((self.tmp.parent / "escape.txt").exists())

    def test_refuses_backup_inside_private_directory(self):
        with self.assertRaises(backup.BackupError):
            backup.create_backup(self.private / "backups", db_path=self.db, private_root=self.private)

    def test_symlinks_in_private_directory_not_followed(self):
        secret = self.tmp / "outside-secret.txt"
        secret.write_text("not a photo")
        os.symlink(secret, self.private / "link.txt")
        path = self.make()
        self.assertFalse((path / "private" / "link.txt").exists())

    def test_prune_keeps_newest(self):
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        made = [self.make(now=base + timedelta(days=i)) for i in range(4)]
        backup.make_archive(made[0])
        removed = backup.prune_backups(self.dest, keep=2)
        self.assertEqual([p.name for p in backup.list_backups(self.dest)], [made[3].name, made[2].name])
        self.assertIn(made[0].name + ".tar.gz", removed)

    def test_backup_command_and_verify_command(self):
        with mock.patch("ops.backup.live_db_path", return_value=self.db), \
                override_settings(PRIVATE_FILES_ROOT=self.private, BACKUP_DIR=self.dest):
            out = io.StringIO()
            call_command("backup_data", "--archive", stdout=out)
            self.assertIn("Backup verified", out.getvalue())
            out = io.StringIO()
            call_command("verify_backup", stdout=out)
            self.assertIn("Backup OK", out.getvalue())
            newest = backup.list_backups(self.dest)[0]
            self.assertTrue(newest.is_dir())
            (newest / "db.sqlite3").write_bytes(b"corrupt")
            with self.assertRaises(CommandError):
                call_command("verify_backup", str(newest), stdout=io.StringIO(), stderr=io.StringIO())


class RestoreTests(BackupFixture):
    def setUp(self):
        super().setUp()
        self.good = self.make()
        # Live state diverges after the backup: a project is renamed and a photo replaced.
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("UPDATE estimates_project SET title = 'Changed after backup'")
            conn.commit()
        (self.private / self.photo_names[0]).write_bytes(b"newer content")
        (self.private / "photos" / "new.jpg").write_bytes(b"added later")
        self.flag = self.tmp / "MAINTENANCE"
        self.safety = self.tmp / "safety"

    def restore(self, path=None):
        return backup.restore_backup(path or self.good, db_path=self.db, private_root=self.private,
                                     safety_dest=self.safety, flag_path=self.flag)

    def test_restore_replaces_database_and_photos_with_safety_backup(self):
        result = self.restore()
        self.assertEqual(self.titles(self.db), ["Fictional Lane"])
        self.assertTrue((self.private / self.photo_names[0]).read_bytes().startswith(b"\xff\xd8fictional"))
        self.assertFalse((self.private / "photos" / "new.jpg").exists())
        self.assertFalse(self.flag.exists())
        safety = Path(result["safety_backup"])
        self.assertIn("pre-restore", safety.name)
        self.assertEqual(backup.verify_backup(safety)[0], [])
        self.assertEqual(self.titles(safety / "db.sqlite3"), ["Changed after backup"])
        self.assertEqual([p.name for p in self.tmp.iterdir() if ".restore-" in p.name or ".replaced-" in p.name], [])

    def test_restore_from_archive(self):
        self.restore(backup.make_archive(self.good))
        self.assertEqual(self.titles(self.db), ["Fictional Lane"])

    def test_corrupt_backup_never_touches_live_data(self):
        (self.good / "private" / self.photo_names[1]).write_bytes(b"tampered")
        with self.assertRaises(backup.BackupError):
            self.restore()
        self.assertEqual(self.titles(self.db), ["Changed after backup"])
        self.assertEqual((self.private / self.photo_names[0]).read_bytes(), b"newer content")
        self.assertFalse(self.flag.exists())

    def test_backup_from_newer_code_refused(self):
        with closing(sqlite3.connect(self.db)) as conn:
            conn.execute("INSERT INTO django_migrations (app, name, applied) VALUES ('ops', '9999_future', '2026-01-01')")
            conn.commit()
        newer = self.make(label="newer")
        self.assertTrue(any("newer code" in w for w in backup.verify_backup(newer)[1]))
        with self.assertRaises(backup.BackupError):
            self.restore(newer)

    def test_command_is_dry_run_by_default_and_requires_confirmation(self):
        with mock.patch("ops.backup.live_db_path", return_value=self.db), \
                override_settings(PRIVATE_FILES_ROOT=self.private, BACKUP_DIR=self.safety, MAINTENANCE_FLAG_PATH=self.flag):
            out = io.StringIO()
            call_command("restore_backup", str(self.good), stdout=out)
            self.assertIn("Dry run only", out.getvalue())
            self.assertEqual(self.titles(self.db), ["Changed after backup"])
            with self.assertRaises(CommandError):
                call_command("restore_backup", str(self.good), "--apply", "--confirm", "wrong", stdout=io.StringIO())
            self.assertEqual(self.titles(self.db), ["Changed after backup"])
            call_command("restore_backup", str(self.good), "--apply", "--confirm", self.good.name, stdout=io.StringIO())
            self.assertEqual(self.titles(self.db), ["Fictional Lane"])


class ReleaseCheckTests(TestCase):
    def test_default_password_fails_release_check(self):
        get_user_model().objects.create_user("owner", password="Test-only-123456")
        out = io.StringIO()
        with self.assertRaises(CommandError):
            call_command("check_production", stdout=out)
        self.assertIn("[FAIL] Owner password is not a known default", out.getvalue())
        self.assertIn("[FAIL] Django deployment checks", out.getvalue())

    def test_second_account_fails_release_check(self):
        get_user_model().objects.create_user("owner", password=PASSWORD)
        get_user_model().objects.create_user("second", password=PASSWORD)
        out = io.StringIO()
        with self.assertRaises(CommandError):
            call_command("check_production", stdout=out)
        self.assertIn("[FAIL] Exactly one active user account (found 2)", out.getvalue())


class ScheduleTests(SimpleTestCase):
    def test_seconds_until_next_run(self):
        now = datetime(2026, 1, 1, 6, 30, tzinfo=timezone.utc)
        self.assertEqual(seconds_until(7, now), 1800)
        self.assertEqual(seconds_until(6, now), 23.5 * 3600)
