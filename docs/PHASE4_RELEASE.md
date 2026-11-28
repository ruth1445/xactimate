# Phase 4 (branch `phase-4-release`): deployment, security and reliability

This phase adds a new app, `ops`, and deployment files. It does not change any other app's models,
views, forms, templates, URLs or migrations.

## Shared-file changes (all additive, for merging with other phase branches)

| File | Change | Merge guidance |
|---|---|---|
| `config/settings.py` | One block appended at the end: `INSTALLED_APPS += ["ops"]`, middleware inserted by position, security/session/upload/logging/backup settings, and env validation. The lists at the top are untouched. | Keep both sides. Other phases' `INSTALLED_APPS` additions at the top need no change. |
| `config/urls.py` | **Unchanged.** `/healthz` is served by middleware, and rate limiting wraps the existing `login` route through middleware and signals. | — |
| `requirements.txt` | `+ PyJWT[crypto]>=2.10,<3` | Keep both sides. |
| `render.yaml` | Start command `bash scripts/start.sh`, `healthCheckPath`, `autoDeploy: false`, extra env vars. | Take this side. |
| `.github/workflows/tests.yml` | Runs on every branch. Adds jobs for 3.13, production config, audit and hygiene. | Take this side. |
| `README.md` | Deployment section points to `docs/`. | Keep both. |

New files: `ops/` (app, migration `ops.0001_initial`, middleware, commands, tests), `scripts/start.sh`,
`gunicorn.conf.py`, and `docs/{DEPLOYMENT,SECURITY,BACKUP_RESTORE,RELEASE_CHECKLIST,PHASE4_RELEASE}.md`.

## What other phases must know

- **Every route must require login.** `ops.tests.test_security.AuthenticationSurfaceTests.test_every_route_requires_login`
  walks the whole URL tree. A view that serves content to an anonymous user fails CI. The test accepts 302-to-login or 405.
- **CSP forbids inline `<script>`.** Serve JS as a static file and add production static serving (see SECURITY.md).
- **Request bodies are capped at 12 MB** (`MAX_REQUEST_BODY_BYTES`), with at most 5 files per request.
  A feature that needs more should raise the setting deliberately.
- **Files on disk:** anything that must survive deploys and appear in backups belongs under `PRIVATE_FILES_ROOT`.
  `backup_data` copies that whole tree. Database rows in new apps are backed up automatically.
- **Logs** are redacted, but don't log customer, claim or address values in the first place.
