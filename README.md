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

## Deployment preparation (not provisioned)

The Render blueprint describes a paid starter web service with persistent storage. Review pricing before creating resources. Use a private repository and connect it to Render. Set DJANGO_ALLOWED_HOSTS to the intended host name(s) without scheme, and DJANGO_CSRF_TRUSTED_ORIGINS to corresponding HTTPS origins. Render's external hostname is added automatically. The secret is generated on Render; never commit it. SQLite must remain at /var/data/db.sqlite3. Migrations run at service start; back up before changes. Run python manage.py createsuperuser from the service shell once the database has been initialized. Create only the intended owner's login.

Before any real customer data is entered:
- Configure HTTPS, custom domain DNS, an email-restricted access gateway (e.g. Cloudflare Access), and MFA; prevent direct-origin bypass, including disabling the default hostname or enforcing gateway identity at the origin.
- Add login rate limiting, set a strong unique password, review Django deployment checks and confirm all routes are protected.
- Configure encrypted offsite SQLite backups via the SQLite online backup API, and test restoration. Disk snapshots alone are not a full backup policy.
- Verify provider and customer data handling requirements; avoid uploading sensitive material to external services.
- Validate calculations and PDFs with anonymized real estimates, including tax treatment and carrier acceptance.

For production use, review dependencies and security configuration. The blueprint is a starting point, not a deployed or security-audited application. No paid resources have been created by adding this file.

## Phase 2

- Reusable scopes from custom work items, independently sourced catalogue prices or existing projects. Apply to a non-completed project, then review quantities, prices and duplicates.
- Private JPEG/PNG photo uploads, sanitized copies and thumbnails, room and inspection notes, authenticated downloads and optional photo PDF reports (24 selected photos maximum).
- Saved numbered estimate revisions, revision comparisons and snapshot PDFs. Revisions are not a database-level immutable audit trail and do not include photos.

Run pip install -r requirements.txt and python manage.py migrate after upgrading. Back up both the SQLite database and PRIVATE_FILES_ROOT; on Render they default to locations on the persistent disk. Use only fictional data until security, backup restoration and business validation are complete.

See PHASE2_TEMPLATES.md and docs/PHASE2_CLAUDE.md for module details.

## Phase 4: reports and price imports

- Company profile with optional private logo, used on a professional estimate PDF: cover page, summary, costs grouped by room and repair category, page numbers and an optional photo appendix. Works for the current estimate or any saved revision (using its stored prices).
- Spreadsheet-safe CSV export of line items and totals.
- CSV price catalogue import with a sample file, strict validation, preview, explicit duplicate handling and all-or-nothing transactions; search and filter prices by category, region and import.

Run python manage.py migrate after upgrading. The standard and revision PDFs are unchanged. See docs/PHASE4_REPORTS.md for details and integration hooks.

## Next phases

Room geometry and interactive sketching, optional assistance with human review. Insurer interoperability and licensed regional prices require separate authorization and validation.
