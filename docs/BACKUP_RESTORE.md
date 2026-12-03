# Backups, integrity checks and restore

All commands run from the repository root, which is the Render **Shell** in production. They use
`DATABASE_PATH`, `PRIVATE_FILES_PATH` and `BACKUP_DIR` from the environment.

## What a backup contains

```
/var/data/backups/estimate-desk-20261128T070000Z[-label]/
  manifest.json   format, creation time, applied migrations, SHA-256 + size of every file
  db.sqlite3      consistent copy made with the SQLite online backup API (safe while the app runs)
  private/...     every photograph and thumbnail from PRIVATE_FILES_ROOT (regular files only)
```

- Backups are built in a hidden `.partial` directory. Each one is checked with `PRAGMA integrity_check`
  and `foreign_key_check`, checksummed, and only then renamed into place.
- Directories are created `0700` and files `0600`. Symlinks in the photo directory are not followed.
- The database is copied before the photos. A photo uploaded during a backup can therefore show up as
  an unreferenced extra file, but a row can't point at a file that was never copied. Rows whose file was
  already missing are listed under `missing_photo_files` and reported as a warning.
- **Backups are not encrypted at rest on the Render disk.** They rely on the disk's access controls,
  like the live data. Encrypt every copy that leaves Render (see DEPLOYMENT.md §5).

## Commands

| Command | What it does |
|---|---|
| `python manage.py backup_data [--label X] [--archive] [--keep N] [--no-prune]` | Creates and verifies a backup, optionally also a `.tar.gz`, then prunes to `BACKUP_KEEP` |
| `python manage.py verify_backup [PATH]` | Fully verifies a backup directory or `.tar.gz` (default: the newest); non-zero exit on failure |
| `python manage.py restore_backup PATH` | **Dry run**: verifies and explains what would change |
| `python manage.py restore_backup PATH --apply --confirm NAME` | Performs the restore (see below) |
| `python manage.py run_backup_schedule [--once]` | Daily loop started by `scripts/start.sh` when `BACKUP_SCHEDULE_ENABLED=1` |
| `python manage.py check_production --verify-latest` | Release checks, including backup age and verification of the newest backup |

`verify_backup` fails when any of these is true:
- the manifest is missing or unreadable;
- a manifest path is absolute or contains `..`;
- a file is missing, has the wrong size or has the wrong checksum;
- a file is present that the manifest doesn't list;
- the SQLite integrity or foreign-key check fails;
- a `.tar.gz` can't be extracted under Python's `data` filter (path traversal, links pointing outside, device files).

It warns when photo rows reference missing files, or when the backup has migrations this code doesn't know.

## Safe restore procedure

1. **Choose the backup.** Run `ls /var/data/backups` and pick a name.
2. **Dry run:** `python manage.py restore_backup /var/data/backups/<name>`. Read the warnings.
   - If it says the backup was made by **newer code**, deploy that code version first. The restore refuses otherwise.
3. **Apply:** `python manage.py restore_backup /var/data/backups/<name> --apply --confirm <name>`. In order, it:
   1. verifies the backup again (an archive is extracted to a temporary directory first);
   2. turns on **maintenance mode** (`/var/data/MAINTENANCE`), so every page returns 503 and `/healthz` stays 200;
   3. takes a **safety backup** of the current state (`...-pre-restore`) and verifies it, stopping if that fails;
   4. stages the photos beside the live directory, then writes the database with the SQLite online
      backup API and checks the result's integrity;
   5. swaps in the photo directory with renames and removes the replaced copy, which is still in the safety backup;
   6. turns maintenance mode off, even if a step failed.
4. Run `python manage.py migrate --noinput`. This is needed when the backup predates the current code's migrations.
5. Sign in. Check the dashboard counts, one project, its photos and a PDF.
6. Run `python manage.py check_production --verify-latest`.

To undo a restore, restore the `...-pre-restore` backup the same way.

If the process dies part-way and leaves the flag file, the site stays in maintenance mode. Check
`verify_backup` and `sqlite3 $DATABASE_PATH 'PRAGMA integrity_check'`, then either rerun the restore or
restore the safety backup. Once the state is good, remove the flag with `rm /var/data/MAINTENANCE`.

## Restoring from an off-Render copy

Decrypt it locally (`age -d ...`) and run `verify_backup` on the archive. Upload it with
`scp -s file <service>@ssh.<region>.render.com:/var/data/backups/`. Then follow the safe restore
procedure with the `.tar.gz` path. The `--confirm` value is the archive file name.

## Restore drill (do this before real data, then quarterly)

On a local checkout with `DJANGO_DEBUG=1` and a throwaway `DATABASE_PATH`:
1. Create fictional data, including a photo.
2. Run `backup_data`.
3. Change and delete some data.
4. Restore the backup and confirm the original data is back.
5. Record the date in the release checklist.
