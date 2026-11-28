# Security controls: implemented vs. provider configuration

**Implemented** means the code exists in this repository and is covered by tests in `ops/tests/`.
**Provider** means a setting someone must make at Render, Cloudflare, GitHub or the DNS provider. None
of the provider settings below have been made.

| Area | Implemented in the application | Still requires provider configuration |
|---|---|---|
| Accounts | No registration, password-reset or admin routes. No users or fixtures shipped. Passwords need 12+ characters plus Django's common, numeric and similarity validators. `check_production` fails if there is not exactly one active account, or if that account uses a known default or example password. | Create the single owner with `createsuperuser` in the Render Shell, using a unique passphrase. |
| Sign-in rate limiting | Persistent database counters (survive restarts). 5 failures per username or 20 per client address within 15 minutes → 15-minute lockout (429 + `Retry-After`). Counters reset on success. Keys are HMACs, never raw usernames or IPs. Spoofed left-most `X-Forwarded-For` entries are ignored. | None. Cloudflare rate limiting can be added as an extra layer. |
| Sessions | Session rotates at sign-in. 1 h idle and 8 h absolute timeouts. Cookie expires when the browser closes. `HttpOnly`, `SameSite=Lax`, `Secure`, `__Host-` prefixed cookie names. Logout is POST-only. | Keep the Access session duration at 8 h or less. |
| MFA | Not implemented in the app, which has no TOTP. | **Required:** Cloudflare Access with independent MFA (TOTP/WebAuthn) or IdP MFA (`amr`). MFA on GitHub, Render, Cloudflare, the registrar and e-mail. |
| Identity gateway | `CF_ACCESS_ENABLED=1` checks `Cf-Access-Jwt-Assertion` on every request: RS256 only, keys from the team certs endpoint, exact issuer, AUD, exp/iat/nbf, and the e-mail on an allow-list. It fails closed. The onrender.com host is dropped from `ALLOWED_HOSTS`. | Create the Access application and policy, set the four `CF_ACCESS_*` variables, and disable the Render subdomain. |
| Origin bypass | JWT validation (above) plus Host validation. `CF-Connecting-IP` is trusted only while JWT validation is on. | Disable the Render subdomain. Never publish the origin hostname. |
| Production config | Settings refuse to start when DEBUG is on under Render, or when any of these is wrong: the secret is weak or a placeholder; hosts or origins are missing, wildcards or non-HTTPS; data paths are relative or off the disk; backup and photo directories overlap; Cloudflare settings are incomplete; numeric settings are invalid. CI runs `check --deploy --fail-level WARNING`. | Set the environment variables (DEPLOYMENT.md). |
| HTTPS | SSL redirect, HSTS for 1 year with includeSubDomains (configurable), secure cookies, proxy-header trust only on Render. HSTS preload is off on purpose. | Custom domain plus certificate at Render. Cloudflare SSL mode Full or Full (strict), never Flexible. |
| Headers | CSP (`default-src 'self'`, no inline script, `frame-ancestors 'none'`, `object-src 'none'`, `base-uri 'none'`, `form-action 'self'`), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`, COOP and CORP `same-origin`, Permissions-Policy, `Cache-Control: no-store`, `X-Robots-Tag: noindex`. | None. |
| Upload and request limits | Bodies over 12 MB → 413 before parsing. Invalid lengths → 400. Chunked bodies without a length → 411. 2.5 MB non-file form data. At most 5 files per request. Uploaded files are stored `0600`. Photos (Phase 2) are additionally capped at 10 MB / 40 MP and re-encoded. gunicorn caps request lines, header count and header size. | Optional: Cloudflare WAF and size rules. |
| Health | `/healthz` returns only `{"status": ...}`. It needs no auth, cookies or valid Host, accepts GET/HEAD only, and logs failure detail rather than returning it. | Render `healthCheckPath` (already in `render.yaml`). |
| Logging | Logs go to stdout and pass a redaction filter plus formatter. Request objects are dropped. Query strings, e-mails, JWTs, cookies and `password=`/`secret=` values are redacted, including in tracebacks. Gunicorn access logs record method, path, status, size and time only, with no query string, IP, user agent or referrer. Auth events log a truncated keyed pseudonym. | Render log retention. Do not forward logs to third parties without reviewing them. |
| Backups | SQLite online backups and photo copies with checksummed manifests, integrity checks, safe archives, retention, a daily schedule, a pre-migration backup, and a verified safety backup before every restore. | Render disk snapshots (automatic). **Encrypted offsite copies are manual and not implemented.** |
| CI | Every branch and PR runs tests (Python 3.12 and 3.13), migration drift, production-mode deploy checks, a backup round-trip, a refusal test for unsafe config, `pip-audit`, and a check for committed DB, backup, key or env files. | Branch protection on `main` requiring these checks. |

## CSP and other phases

The policy allows inline `style` attributes, which current templates use, but **not inline `<script>`**.
A phase that adds JavaScript, such as the sketch editor, should serve it as a static file. Static
files are not yet served in production (no `STATIC_ROOT`/WhiteNoise), so whoever adds the first JS file
must also add static serving. Until then, a narrowly scoped `DJANGO_CONTENT_SECURITY_POLICY` override
is possible but weaker. Prefer nonces or hashes over `'unsafe-inline'`.

## Known limitations

- The Django password is the only in-app factor. MFA depends on Cloudflare Access being enabled.
- A username lockout can be triggered by anyone who can reach the sign-in page. With Access enforced,
  only the authorized identity can reach it.
- Backups on the Render disk share its failure domain. Snapshots and offsite copies are the mitigation.
- Revision immutability (Phase 2) is enforced at the ORM level only.
- No malware scanning of uploads. Images are decoded and re-encoded, which strips metadata and active content.
