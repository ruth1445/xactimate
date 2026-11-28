# Release-readiness checklist

Copy this list into the release PR and tick each item with a date and initials. **Do not enter real
customer data until every item in sections A–E is ticked.**

## A. Code and CI (repository)
- [ ] All "Django checks" jobs are green on the release commit: tests on 3.12 and 3.13, production-config, dependency-audit, data hygiene.
- [ ] `python manage.py makemigrations --check --dry-run` reports no changes.
- [ ] Integration branches from other phases are merged. `INSTALLED_APPS` still contains every app and every existing URL still resolves (`ops/tests/test_security.py::test_every_route_requires_login` passes).
- [ ] Any new JavaScript works under the CSP (no console CSP violations) and static serving is configured if needed.
- [ ] No secrets, databases, photos, backups or `.env` files are in Git history.

## B. Render (provider)
- [ ] Paid instance with the `/var/data` disk. `PYTHON_VERSION` is pinned to a supported patch release.
- [ ] Environment variables are set as in DEPLOYMENT.md, and the deploy log shows no "Unsafe environment configuration".
- [ ] `/healthz` returns `{"status": "ok"}` and Render shows the service as healthy.
- [ ] Auto-deploy is off. MFA is on for the Render account.
- [ ] Render subdomain is **disabled**. `https://<service>.onrender.com/` returns 404 or 403.

## C. Domain, HTTPS and Access (provider)
- [ ] The custom domain is verified and its certificate issued. HTTP redirects to HTTPS. Cloudflare SSL mode is Full or Full (strict).
- [ ] The Cloudflare record is Proxied. The Access application covers the hostname.
- [ ] The policy includes only the owner's e-mail and **requires MFA**: independent TOTP/WebAuthn, or IdP `amr=mfa`. No One-time-PIN-only login, Bypass policy or service token.
- [ ] `CF_ACCESS_ENABLED=1` with the team domain, AUD and e-mail set. Optionally also set `DJANGO_REQUIRE_CF_ACCESS=1`.
- [ ] A private browser window shows the Access login, then MFA, then the Django sign-in.
- [ ] `curl` to the custom domain without an Access session never reaches the app.
- [ ] MFA is on for GitHub, Cloudflare, the registrar and the e-mail account.

## D. Account and application (Render Shell)
- [ ] Exactly one owner account, created with a unique 14+ character passphrase stored in a password manager.
- [ ] Six wrong passwords produce the "Too many sign-in attempts" page. The lock clears after 15 minutes.
- [ ] `python manage.py check_production --verify-latest` shows no FAIL lines and every WARN line is understood.
- [ ] Response headers on a page include CSP, HSTS, `X-Frame-Options: DENY` and `Cache-Control: no-store`.

## E. Backups and recovery
- [ ] `BACKUP_SCHEDULE_ENABLED=1`. A scheduled backup appeared in `/var/data/backups` within 26 h, and `verify_backup` passes on it.
- [ ] Restore drill completed (BACKUP_RESTORE.md). Date: ______
- [ ] First encrypted off-Render copy made, verified and stored. The decryption key is stored separately. Date: ______
- [ ] Render disk snapshots are visible on the Disk page.
- [ ] Rollback procedure read. You know which `pre-migrate` backup matches which deploy.
- [ ] Disk usage is below 60% with `BACKUP_KEEP` backups present.

## F. Business validation (outside this repository)
- [ ] Calculations and PDFs validated against anonymized real estimates.
- [ ] Data-handling obligations (customer, carrier, jurisdiction) reviewed for Render, Cloudflare and offsite storage.

## Ongoing
- Weekly: check the logs for repeated "Sign-in failed" or "Cloudflare Access validation failed" entries, and make an offsite copy.
- Monthly: run `check_production --verify-latest`, review `pip-audit`/Dependabot results, and confirm the Access policy is unchanged.
- Quarterly: run the restore drill.
