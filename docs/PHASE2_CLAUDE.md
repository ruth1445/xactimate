# Phase 2 (branch `phase-2-claude`): photos and revision history

New apps: `photos` (private image storage, thumbnails, PDF photo section) and `revisions` (immutable estimate snapshots).

## Shared-file changes for integration (all additive)
| File | Change |
|---|---|
| `config/settings.py` | `"photos", "revisions"` appended to `INSTALLED_APPS`; new `PRIVATE_FILES_ROOT` (env `PRIVATE_FILES_PATH`; else a `private/` folder beside `DATABASE_PATH`, so on Render it lands on `/var/data/private`; else `./private_files`). |
| `config/urls.py` | Two `include()` lines after `estimates.urls` (`photos.urls`, `revisions.urls`). |
| `estimates/pdf.py` | `make_pdf(project, extra_story=None, subtitle=None)`: optional args, default behaviour unchanged. |
| `templates/project.html` | Two buttons ("Photos", "Revisions") added in the header action row. `base.html` is untouched. |
| `requirements.txt` | `pillow>=11,<14`. |
| `.gitignore` | `private_files/`, `private/`. |

Likely merge conflicts with `phase-2-templates`: `INSTALLED_APPS`, `config/urls.py` include lines, and `templates/project.html` action row (resolve by keeping both sides). No model, migration or URL-name collisions expected (URL names: `photo_*`, `project_pdf_photos`, `revision_*`).

## Behaviour notes
- Photos are validated by decoded content (Pillow), extension must match format, 10 MB / 40 MP / 60-per-project limits. Uploads are re-encoded, which strips EXIF/GPS. Files are stored under random names in private storage and served only by owner-checked views (non-owners get 404).
- PDF with photos: `/projects/<id>/photos/pdf/`; per-photo "Include in PDF report" flag, max 24 photos per report. The standard PDF is unchanged.
- Revisions are append-only (model/queryset guards plus a unique `(project, number)` constraint); they store their own copy of project details, line values and totals and have no link to the price catalogue. Revision PDFs render from the stored snapshot. Compare works between two revisions or a revision and the current estimate.

## Limitations
- Immutability is enforced in the ORM; raw SQL or admin-level database access could still alter rows.
- Photos are not part of revisions (a revision PDF has no photos).
- Photo files are not covered by any backup the database may have; back up `PRIVATE_FILES_ROOT` too.
- Orphaned files could remain if the process dies between file write and row creation.
