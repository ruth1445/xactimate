"""SQLite online backups, private photograph backups, integrity verification and safe restore.

Backup layout (a directory, optionally also packed as a .tar.gz):

    estimate-desk-YYYYMMDDTHHMMSSZ[-label]/
        manifest.json     format, timestamps, migrations, per-file SHA-256 and size
        db.sqlite3        consistent copy made with the SQLite online backup API
        private/...       copy of PRIVATE_FILES_ROOT (photographs and thumbnails)

Backups are written to a hidden ".partial" directory and renamed into place only once complete,
so an interrupted run can never be mistaken for a good backup.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import tarfile
import tempfile
from contextlib import closing, contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath

PREFIX = "estimate-desk-"
MANIFEST = "manifest.json"
DB_NAME = "db.sqlite3"
PRIVATE_DIR = "private"
FORMAT = 1
DIR_MODE, FILE_MODE = 0o700, 0o600


class BackupError(Exception):
    pass


def live_db_path():
    """Path of the configured SQLite database (single place so tests and commands agree)."""
    from django.conf import settings
    return Path(settings.DATABASES["default"]["NAME"])


def _now():
    return datetime.now(timezone.utc)


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _mkdir_private(path):
    path.mkdir(mode=DIR_MODE, parents=True, exist_ok=True)
    os.chmod(path, DIR_MODE)


def _sqlite_copy(source, destination):
    """Copy a live SQLite database page-by-page with the online backup API (safe while in use)."""
    with closing(sqlite3.connect(f"file:{source}?mode=ro", uri=True, timeout=30)) as src, \
            closing(sqlite3.connect(destination, timeout=30)) as dst:
        src.backup(dst)


def sqlite_problems(path):
    """Return integrity and foreign-key problems for a SQLite file (empty list when healthy)."""
    try:
        with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as conn:
            result = [row[0] for row in conn.execute("PRAGMA integrity_check")]
            problems = [] if result == ["ok"] else [f"integrity_check: {r}" for r in result[:5]]
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                problems.append("foreign_key_check reported violations")
            return problems
    except sqlite3.DatabaseError as exc:
        return [f"database unreadable: {exc}"]


def applied_migrations(db_path):
    try:
        with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
            rows = conn.execute("SELECT app, name FROM django_migrations ORDER BY app, name").fetchall()
    except sqlite3.DatabaseError:
        return {}
    result = {}
    for app, name in rows:
        result.setdefault(app, []).append(name)
    return result


def referenced_private_files(db_path):
    """Storage names referenced by photo rows, read straight from the SQLite file (read-only)."""
    try:
        from django.apps import apps
        model = apps.get_model("photos", "ProjectPhoto")
    except LookupError:
        return set()
    table = model._meta.db_table
    columns = [model._meta.get_field(n).column for n in ("image", "thumbnail")]
    try:
        with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)) as conn:
            rows = conn.execute(f'SELECT "{columns[0]}", "{columns[1]}" FROM "{table}"').fetchall()
    except sqlite3.DatabaseError:
        return set()
    return {name for row in rows for name in row if name}


def _copy_private_tree(source, destination):
    """Copy regular files only (no symlinks), with private permissions. Returns relative paths."""
    copied = []
    _mkdir_private(destination)
    if not source.exists():
        return copied
    for root, dirs, files in os.walk(source, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not (Path(root) / d).is_symlink())
        rel_root = Path(root).relative_to(source)
        for d in dirs:
            _mkdir_private(destination / rel_root / d)
        for name in sorted(files):
            src = Path(root) / name
            if src.is_symlink() or not src.is_file():
                continue
            dst = destination / rel_root / name
            shutil.copyfile(src, dst)
            os.chmod(dst, FILE_MODE)
            copied.append((rel_root / name).as_posix())
    return copied


def _file_entries(backup_dir):
    entries = {}
    for root, _, files in os.walk(backup_dir):
        for name in files:
            path = Path(root) / name
            rel = path.relative_to(backup_dir).as_posix()
            if rel != MANIFEST:
                entries[rel] = {"sha256": sha256(path), "size": path.stat().st_size}
    return dict(sorted(entries.items()))


def create_backup(dest_root, *, db_path, private_root, label="", now=None):
    """Create a verified backup directory under dest_root and return its path."""
    dest_root, db_path, private_root = Path(dest_root), Path(db_path), Path(private_root)
    if not db_path.is_file():
        raise BackupError("Database file does not exist.")
    resolved_private, resolved_dest = private_root.resolve(), dest_root.resolve()
    if resolved_dest == resolved_private or resolved_private in resolved_dest.parents \
            or resolved_dest in resolved_private.parents:
        raise BackupError("Backup directory must not overlap the private files directory.")
    now = now or _now()
    safe_label = "".join(c for c in label.lower() if c.isalnum() or c == "-")[:24]
    name = PREFIX + now.strftime("%Y%m%dT%H%M%SZ") + (f"-{safe_label}" if safe_label else "")
    _mkdir_private(dest_root)
    final, work = dest_root / name, dest_root / f".{name}.partial"
    if final.exists():
        raise BackupError(f"Backup {name} already exists.")
    shutil.rmtree(work, ignore_errors=True)
    _mkdir_private(work)
    try:
        _sqlite_copy(db_path, work / DB_NAME)
        os.chmod(work / DB_NAME, FILE_MODE)
        problems = sqlite_problems(work / DB_NAME)
        if problems:
            raise BackupError("Database copy failed integrity check: " + "; ".join(problems))
        # Database first, then files: a photo added meanwhile only leaves an unreferenced extra file.
        _copy_private_tree(private_root, work / PRIVATE_DIR)
        files = _file_entries(work)
        referenced = referenced_private_files(work / DB_NAME)
        missing = sorted(n for n in referenced if f"{PRIVATE_DIR}/{n}" not in files)
        manifest = {
            "format": FORMAT, "application": "estimate-desk", "created_at": now.isoformat(),
            "label": safe_label, "database": DB_NAME, "migrations": applied_migrations(work / DB_NAME),
            "private_dir": PRIVATE_DIR, "photo_file_references": len(referenced),
            "missing_photo_files": missing, "files": files,
        }
        manifest_path = work / MANIFEST
        manifest_path.write_text(json.dumps(manifest, indent=2, sort_keys=True))
        os.chmod(manifest_path, FILE_MODE)
        os.rename(work, final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return final


def make_archive(backup_dir):
    """Pack a backup directory as <name>.tar.gz (mode 0600) beside it, for transfer off the disk."""
    backup_dir = Path(backup_dir)
    archive = backup_dir.with_name(backup_dir.name + ".tar.gz")
    fd = os.open(archive, os.O_WRONLY | os.O_CREAT | os.O_EXCL, FILE_MODE)
    with os.fdopen(fd, "wb") as raw, tarfile.open(fileobj=raw, mode="w:gz") as tar:
        tar.add(backup_dir, arcname=backup_dir.name)
    return archive


@contextmanager
def opened_backup(path):
    """Yield a backup directory for a directory or a .tar.gz archive (extracted safely to a temp dir)."""
    path = Path(path)
    if path.is_dir():
        yield path
        return
    if not (path.is_file() and path.name.endswith(".tar.gz")):
        raise BackupError("Backup must be a backup directory or a .tar.gz archive.")
    with tempfile.TemporaryDirectory(prefix="estimate-desk-verify-") as tmp:
        try:
            with tarfile.open(path, "r:gz") as tar:
                tar.extractall(tmp, filter="data")  # rejects absolute paths, '..', links outside, devices
        except (tarfile.TarError, OSError) as exc:
            raise BackupError(f"Archive could not be extracted safely: {exc}") from None
        roots = [p for p in Path(tmp).iterdir() if p.is_dir()]
        if len(roots) != 1:
            raise BackupError("Archive must contain exactly one backup directory.")
        yield roots[0]


def known_migrations():
    from django.db.migrations.loader import MigrationLoader
    return set(MigrationLoader(None, ignore_no_migrations=True).disk_migrations)


def verify_backup_dir(backup_dir):
    """Return (errors, warnings, manifest) for an unpacked backup directory."""
    backup_dir = Path(backup_dir)
    errors, warnings = [], []
    try:
        manifest = json.loads((backup_dir / MANIFEST).read_text())
    except FileNotFoundError:
        return ["manifest.json is missing"], warnings, None
    except (ValueError, OSError) as exc:
        return [f"manifest.json unreadable: {exc}"], warnings, None
    if manifest.get("format") != FORMAT or manifest.get("application") != "estimate-desk":
        return ["manifest format or application not recognised"], warnings, manifest
    expected = manifest.get("files") or {}
    for rel, meta in expected.items():
        pure = PurePosixPath(rel)
        if pure.is_absolute() or ".." in pure.parts:
            errors.append(f"unsafe path in manifest: {rel}")
            continue
        path = backup_dir / pure
        if path.is_symlink() or not path.is_file():
            errors.append(f"missing file: {rel}")
        elif path.stat().st_size != meta.get("size") or sha256(path) != meta.get("sha256"):
            errors.append(f"checksum mismatch: {rel}")
    for root, _, files in os.walk(backup_dir):
        for name in files:
            rel = (Path(root) / name).relative_to(backup_dir).as_posix()
            if rel != MANIFEST and rel not in expected:
                errors.append(f"unexpected file not in manifest: {rel}")
    if DB_NAME not in expected:
        errors.append("database file not listed in manifest")
    elif not errors:
        errors.extend(sqlite_problems(backup_dir / DB_NAME))
        if not errors:
            for name in sorted(referenced_private_files(backup_dir / DB_NAME)):
                if f"{PRIVATE_DIR}/{name}" not in expected:
                    warnings.append(f"photo row references a file not in the backup: {name}")
    if not errors:
        disk = known_migrations()
        unknown = [f"{app}.{name}" for app, names in (manifest.get("migrations") or {}).items()
                   for name in names if (app, name) not in disk]
        if unknown:
            warnings.append("backup has migrations this code does not know (restore needs newer code): "
                            + ", ".join(sorted(unknown)[:10]))
    return errors, warnings, manifest


def verify_backup(path):
    with opened_backup(path) as backup_dir:
        return verify_backup_dir(backup_dir)


def list_backups(dest_root):
    """Complete backups (directories and archives), newest first."""
    dest_root = Path(dest_root)
    if not dest_root.is_dir():
        return []
    items = [p for p in dest_root.iterdir() if p.name.startswith(PREFIX)
             and ((p.is_dir() and (p / MANIFEST).exists()) or p.name.endswith(".tar.gz"))]
    return sorted(items, key=lambda p: (p.name.removesuffix(".tar.gz"), p.is_dir()), reverse=True)


def backup_created_at(path):
    stamp = Path(path).name[len(PREFIX):len(PREFIX) + 16]
    return datetime.strptime(stamp, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)


def prune_backups(dest_root, keep, protect=()):
    """Delete all but the newest `keep` backups (directory + archive count as one) and stale partials."""
    dest_root = Path(dest_root)
    protect = {Path(p).name.removesuffix(".tar.gz") for p in protect}
    stems = []
    for item in list_backups(dest_root):
        stem = item.name.removesuffix(".tar.gz")
        if stem not in stems:
            stems.append(stem)
    removed = []
    for stem in stems[keep:]:
        if stem in protect:
            continue
        for candidate in (dest_root / stem, dest_root / f"{stem}.tar.gz"):
            if candidate.is_dir():
                shutil.rmtree(candidate)
                removed.append(candidate.name)
            elif candidate.is_file():
                candidate.unlink()
                removed.append(candidate.name)
    cutoff = (_now() - timedelta(days=1)).timestamp()
    for partial in dest_root.glob(f".{PREFIX}*.partial") if dest_root.is_dir() else []:
        if partial.stat().st_mtime < cutoff:
            shutil.rmtree(partial, ignore_errors=True)
            removed.append(partial.name)
    return removed


def restore_backup(path, *, db_path, private_root, safety_dest, flag_path):
    """Verify, take a safety backup of the current state, then restore database and photographs.

    The database is written with the SQLite online backup API (atomic for other connections); the
    photograph directory is staged next to the live one and swapped in with renames. Maintenance mode
    is on for the duration. Returns a dict describing what was done.
    """
    db_path, private_root, flag_path = Path(db_path), Path(private_root), Path(flag_path)
    with opened_backup(path) as backup_dir:
        errors, warnings, manifest = verify_backup_dir(backup_dir)
        if errors:
            raise BackupError("Backup failed verification: " + "; ".join(errors[:5]))
        if any(w.startswith("backup has migrations") for w in warnings):
            raise BackupError("Backup was made by newer code; deploy that code version before restoring.")
        flag_path.parent.mkdir(parents=True, exist_ok=True)
        flag_path.write_text("restore in progress\n")
        try:
            safety = None
            if db_path.exists():
                safety = create_backup(safety_dest, db_path=db_path, private_root=private_root, label="pre-restore")
                safety_errors, _, _ = verify_backup_dir(safety)
                if safety_errors:
                    raise BackupError("Safety backup of the current state failed verification; nothing restored.")
            stamp = _now().strftime("%Y%m%dT%H%M%SZ")
            staging = private_root.with_name(f".{private_root.name}.restore-{stamp}")
            shutil.rmtree(staging, ignore_errors=True)
            try:
                _copy_private_tree(backup_dir / PRIVATE_DIR, staging)
                db_path.parent.mkdir(parents=True, exist_ok=True)
                _sqlite_copy(backup_dir / DB_NAME, db_path)
                problems = sqlite_problems(db_path)
                if problems:
                    raise BackupError("Restored database failed integrity check: " + "; ".join(problems))
                old = private_root.with_name(f".{private_root.name}.replaced-{stamp}")
                if private_root.exists():
                    os.rename(private_root, old)
                os.rename(staging, private_root)
            finally:
                shutil.rmtree(staging, ignore_errors=True)
            shutil.rmtree(old, ignore_errors=True)  # its contents are in the verified safety backup
        finally:
            flag_path.unlink(missing_ok=True)
    return {"restored_from": manifest.get("created_at"), "safety_backup": str(safety) if safety else None,
            "warnings": warnings}
