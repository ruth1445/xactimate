# Estimate Desk

Independent, single-user property repair estimating application. No Verisk code, pricing database, trademarks in the UI, or proprietary integrations are included. The price library starts empty. Never put customer data, real quotes or credentials into Git.

## Phase 1

- Password-protected workspace with no public registration
- Create, edit and search property projects and claim details
- Maintain an independent material, labor and equipment unit-cost catalogue with source and region
- Add custom work items or copy catalogue prices into an estimate
- Calculate rounded line totals, overhead, profit and tax using Decimal
- Export a multi-page itemized PDF
- Scope all projects, prices and PDFs to the authenticated owner

## Run locally (Python 3.12 or newer supported by Django 5.2)

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DJANGO_DEBUG=1
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open http://127.0.0.1:8000/ and sign in with the user you just created. Local development uses a local SQLite database; do not run debug mode on a public server. Windows PowerShell: activate with .venv\Scripts\Activate.ps1 and use $env:DJANGO_DEBUG="1".

To run the tests and check the schema:

```sh
python manage.py test
python manage.py makemigrations --check --dry-run
```

## Example workflow

Create a project, enter independently sourced prices in the price library, add those items with quantities to the project, set rates in project details and download a PDF. Catalogue updates do not change the prices already copied into an estimate. There is currently one editable estimate per project; completed status does not lock it and revision history is not yet implemented.

## Calculation assumptions

USD, quantity precision of three decimal places, unit prices to two places. Each line is rounded half-up to cents before summing. Tax, overhead and profit each apply independently to the direct-cost subtotal; the default is zero. This is a configurable prototype, not a jurisdiction-specific or insurer-approved calculation. Validate the methodology with your actual requirements before professional use. No depreciation, deductible, tax exemptions, separate taxable labor/material rules, or insurance-specific file export yet.

## Deployment, security and backups (Phase 4, not provisioned)

The repository is prepared for one authorized user on Render (paid instance, persistent disk at `/var/data`) behind a custom domain and, optionally, Cloudflare Access with MFA. **No hosting, DNS, Access application or offsite backup has been created.** Applying `render.yaml` or changing DNS is a manual decision.

- [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md): exact Render setup, custom-domain DNS, HTTPS, Cloudflare Access and MFA, backup scheduling, deploy and rollback steps.
- [docs/SECURITY.md](docs/SECURITY.md): which controls the app implements and which still need provider configuration.
- [docs/BACKUP_RESTORE.md](docs/BACKUP_RESTORE.md): online SQLite and photo backups, integrity checks, the safe restore procedure.
- [docs/RELEASE_CHECKLIST.md](docs/RELEASE_CHECKLIST.md): everything to tick before real customer data is entered.

Operational commands: `backup_data`, `verify_backup`, `restore_backup` (dry run unless `--apply --confirm`), `check_production`. The production settings refuse to start with an unsafe configuration. `/healthz` exposes only `{"status": ...}`.

## Phase 2

- Reusable scopes from custom work items, independently sourced catalogue prices or existing projects. Apply to a non-completed project, then review quantities, prices and duplicates.
- Private JPEG/PNG photo uploads, sanitized copies and thumbnails, room and inspection notes, authenticated downloads and optional photo PDF reports (24 selected photos maximum).
- Saved numbered estimate revisions, revision comparisons and snapshot PDFs. Revisions are not a database-level immutable audit trail and do not include photos.

Run pip install -r requirements.txt and python manage.py migrate after upgrading. Back up both the SQLite database and PRIVATE_FILES_ROOT; on Render they default to locations on the persistent disk. Use only fictional data until security, backup restoration and business validation are complete.

See PHASE2_TEMPLATES.md and docs/PHASE2_CLAUDE.md for module details.

## Phase 3 and 4 (integrated release candidate)

- Measurements and persistent floor plan sketching: see docs/PHASE3_MEASUREMENTS.md and docs/PHASE3_SKETCH.md.
- Professional PDF/CSV reports, company branding and price imports: see docs/PHASE4_REPORTS.md.
- Production security and backups: see the deployment and release checklist above.
- Floor plan uses the real measurements API; same-origin static assets are served by WhiteNoise in production. Collect static assets before serving production traffic.
- Optional AI and irregular/3D geometry are deferred. Verify browser flows, calculations, provider configuration and backups before real data.
