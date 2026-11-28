# Phase 4 (branch `phase-4-reports`): professional reports and price imports

New apps: `reporting` (company branding, professional PDF, CSV export) and `price_imports` (CSV price catalogue import, search and filter). Neither changes the calculation engine, the `estimates` models or any earlier migration.

## Shared-file integration hooks (all additive)
| File | Change |
|---|---|
| `config/settings.py` | `"reporting", "price_imports"` appended to `INSTALLED_APPS`. |
| `config/urls.py` | `path("", include("reporting.urls"))` and `path("price-catalogue/", include("price_imports.urls"))` after the Phase 2 includes. |
| `templates/project.html` | "Report & CSV" button in the header action row (before "Download PDF"). |
| `templates/prices.html` | "Filter" and "Import CSV" buttons beside "+ New price" (wrapped in an `.actions` div). |
| `templates/base.html` | "Company" navigation link after "Templates". |
| `.github/workflows/tests.yml` | `"phase-4-**"` added to push branches. |

URL names are namespaced (`reporting:*`, `price_imports:*`); paths are `/reports/company/…`, `/projects/<id>/report/…` and `/price-catalogue/…`, so no collisions with existing routes. Likely merge conflicts with other Phase 3/4 branches: `INSTALLED_APPS`, the `config/urls.py` include list, the `project.html` action row and the `base.html` nav — resolve by keeping both sides.

Reused, unchanged: `estimates.views.get_project` (owner check), `estimates.calculations.money`, `Project.totals()`, `photos.images.process_upload` (logo sanitising), `photos.storage.private_storage`, `photos.pdf.photo_story` (appendix) and revision snapshots.

## Reports (`reporting`)
- **Company profile** (`/reports/company/`): one per user — name, contact, address, phone, email, website, licence number, closing terms, optional logo. Logos are validated by content, re-encoded (metadata stripped), downscaled to 800 px, stored under `PRIVATE_FILES_ROOT/branding/` and served only to their owner. Replaced/removed logos and logos of deleted users are deleted after commit.
- **Professional PDF** (`/projects/<id>/report/`): `reporting/pdf.py` is a separate ReportLab layout — cover page (logo, company, estimate details, total), estimate summary (totals, cost by room, cost by repair category), itemized costs with group subtotals, project notes, terms, and an optional photo appendix. Every page carries "Page X of Y".
- **Versions**: the current estimate or any saved revision. Revision reports use the prices, amounts and totals stored in the revision, so historical figures are preserved even after the estimate or price library changes. Revisions store no photos, so the appendix is only offered for the current estimate.
- **Grouping**: room, then repair category / room / category / single list. Estimate lines store a room (`area`) but no category, so a line's category is taken from an **exact** match (description, unit, source, region) in the owner's price library that resolves to a single category; otherwise it appears under "Other / custom items". When no line has a known category (or no room), grouping falls back automatically. Categories are display labels only.
- **Totals**: grand totals come from `Project.totals()` or the stored revision totals. Group subtotals are sums of the already-rounded line amounts — the same rule the engine uses for direct costs — so they reconcile exactly (covered by tests).
- **CSV export**: one row per line item plus total rows, UTF-8 with BOM. Any text cell starting with `= + - @`, tab, CR/LF or their full-width forms (also after leading spaces) is prefixed with `'` to prevent spreadsheet formula injection. Numbers are written unchanged.
- The existing `estimates.pdf.make_pdf`, `/projects/<id>/pdf/`, the photo PDF and revision PDFs are untouched; tests confirm they still render.

## Price imports (`price_imports`)
- `/price-catalogue/import/` — upload a UTF-8 CSV (≤ 1 MB, ≤ 5,000 rows) after confirming the prices are your own or licensed. A sample file with clearly fictional "Example only" rows is downloadable. No pricing data ships with the app.
- **Validation** (whole file rejected, nothing stored, if anything fails): required columns `category, description, unit, source`; optional `material, labor, equipment, region` (at least one cost column); unknown or repeated columns; column count per row; required values; lengths; control characters; units from the existing list (case-insensitive); amounts as non-negative numbers with ≤ 2 decimals (optional `$`; thousands separators rejected as ambiguous); duplicate rows inside the file.
- **Preview and confirmation**: validated rows are held on a pending `PriceImport` (24-hour lifetime) and shown with any existing matches and their current prices. Nothing touches the price library until the owner confirms.
- **Duplicates**: a row matches an existing price when category, description, unit and region are equal ignoring case and repeated spaces. If any row matches, the owner must explicitly choose *skip*, *update* (overwrite costs and source, recording the previous values in `ImportedPrice.previous`) or *create* (keep both). Update is refused when a row matches more than one existing price. Matches are recalculated at confirmation, so prices added after the preview cannot be overwritten without a choice.
- **Transactions**: the import is claimed (`pending → completed`) and applied inside one `transaction.atomic()` block; any error, including model validation, rolls back every row and leaves the import pending. Double submits apply once.
- Estimate lines and revisions copy prices, so updates to the price library never change existing estimates or historical revisions (covered by tests).
- `/price-catalogue/search/` — search and filter the price library by text, category, region (including "No region") and import batch.

## Limitations
- The acknowledgement checkbox and required `source` column are procedural safeguards; the app cannot detect proprietary data. Only import data you own or are licensed to use.
- Category labels depend on price library matches; editing or deleting the matching price changes the label (never the amount).
- PDFs use the built-in Helvetica font; characters outside Latin-1 may not render.
- CSV formula neutralisation targets spreadsheet apps; other consumers should still treat the file as untrusted text.
