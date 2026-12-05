# Phase 6: Hardening and launch (milestone record, in progress)

Status: **in progress**. Branch `phase-6-hardening`, branched from `main` after PR #6 (`phase-5-completion`) merged.
This record covers the first part of the phase. Items not listed under "Done in this part" are not started.

## Order

Recommended order, kept as given except where noted:
1. H6.1 real email (needed before any invite or reset works outside dev)
2. H6.2 storage adapter
3. H6.3 security headers, CORS, secure cookies (cheap, no decisions needed)
4. H6.4 rate limits (already built earlier; verified here)
5. H6.5 to H6.9 (error tracking, backups, privacy, accessibility, mobile pass)
6. H6.10 to H6.14 (deploy, domain, guides, beta, launch checklist). These need a hosting choice and accounts from you.

## Done in this part

### H6.1 Email (SMTP adapter)
- `SmtpEmailSender` in `backend/app/adapters/email.py`, using the standard library `smtplib`. Any SMTP provider works (Resend, Postmark, Mailgun, SES, or a mail server). Chosen with `EMAIL_BACKEND=smtp` and the `SMTP_*` settings. Dev keeps `console`.
- A missing `SMTP_HOST` with `smtp` set is a startup error, not a silent fallback.
- Send failures raise `EmailDeliveryError` (503, "We could not send the email. Please try again in a few minutes."). Invites keep the invited account so the teacher can resend. Forgot-password still returns the same 202 when the send fails, so it does not reveal which emails exist.
- A line break in a subject is refused before any connection is opened.
- Tests: `tests/test_email_smtp.py`, 12 tests, written first and run failing (ImportError) before the implementation.

**Not verified:** a real email reaching a real inbox. That needs a provider account and credentials, which were not available here. The done-when in TASKS.md is still open.

### H6.2 Storage (S3-compatible adapter)
- `S3FileStorage` in `backend/app/adapters/storage.py`, using `boto3`. Works with Cloudflare R2 (set `S3_ENDPOINT_URL`) or AWS S3. Chosen with `FILE_STORAGE=s3`. Dev keeps `local`.
- Objects are written without a public ACL. A missing object raises `FileNotFoundError`, as the local adapter does, so the cover route still works.
- Keys with `..`, a leading `/`, or a backslash are refused by both adapters.
- The storage object is created once per process, not per request.
- Tests: `tests/test_storage_s3.py`, 14 tests, written first (ImportError) and then passing. Uses a fake S3 client; no network.

**Not verified:** upload and download against a real bucket in production config. That needs a bucket and keys.

### H6.3 Security headers, CORS, secure cookies
- Middleware in `backend/app/http_security.py` adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Content-Security-Policy: default-src 'none'; frame-ancestors 'none'` to every response, errors included.
- `Strict-Transport-Security` is sent only when `SESSION_COOKIE_SECURE=true` (HTTPS production), so local HTTP is not affected.
- CORS allowlist: `APP_BASE_URL` by default, or `CORS_ALLOWED_ORIGINS` (comma-separated). A `*` is refused at startup because cookies are used.
- The session cookie already had `HttpOnly`, `SameSite=lax` and a `Secure` flag from settings. A test now checks the `Secure` flag.
- Tests: `tests/test_security_headers.py`, 12 tests, written first. Two negative tests (no CORS for other origins, no HSTS on HTTP) passed before the change, because the behaviour they guard was absent. They still guard against regressions.
- The frontend calls `/api` on the same origin (Vite proxy in dev). In production, the same-origin setup (for example a host rewrite of `/api`) is preferred, so CORS stays closed. This is a choice to confirm when hosting is picked.

**Not verified:** a scan of the deployed site with a header checker. Nothing is deployed yet.

### H6.4 Rate limits (verified, no code change)
- Already built in earlier phases and covered by `tests/test_rate_limits.py`: login (5 failures per email, 30 per IP, 15-minute block), forgot-password (5 emails per address per window), invites (30 per caller per hour).
- Gap: forgot-password is limited per email only, not per IP. An attacker can spread requests across many addresses. Acceptable for beta; revisit with the rest of the abuse work.

### CI
- `.github/workflows/ci.yml` did not run `npx vitest run`, although the phase checklist requires it. Added the step.
- `.env.example` documents the new settings (email, storage, secure cookies, CORS). Every new value is commented out.

## Checks

Commands run on branch `phase-6-hardening`:

- Backend `uv run pytest -q`: **645 passed**, exit 0. Baseline on `main` was 607; 38 new (12 email, 14 storage, 12 security headers).
- Backend `uv run ruff check app migrations tests`: passes. `uv run ruff format --check app migrations tests`: 96 files already formatted.
- Frontend `npm run lint`: exit 0 (2 existing warnings in `CatalogPage.tsx` and `auth.tsx`, unchanged).
- Frontend `npx prettier --check "src/**/*.{ts,tsx}" vite.config.ts`: passes.
- Frontend `npx vitest run`: 119 passed (unchanged; no frontend code changed in this part).
- Frontend `npm run build`: passes. Booklet chunk is 445 kB, as in Phase 5.

## Not done in this part (with reasons)

- **H6.5 error tracking:** needs a Sentry (or similar) project and DSN from you. Code can be built, but the done-when needs a test error in the dashboard.
- **H6.6 backups:** needs the hosting choice, because the schedule depends on the managed database. A restore into a new database can be tested locally.
- **H6.7 privacy export and delete:** not started. Next in code order after this part.
- **H6.8 accessibility (axe):** not started; needs a browser run.
- **H6.9 mobile pass on a real phone:** needs your phone and the exam and QR flows. Not started.
- **H6.10 deploy, H6.11 domain and email DNS (SPF, DKIM):** need the hosting decision and a domain from you.
- **H6.12 guides, H6.13 beta with 10 to 20 students, H6.14 launch checklist:** guides can be written; the beta and checklist sign-off are human work.

## Open decisions (still open)

- Hosting provider: backend on Render, Railway, or Fly.io; frontend on Vercel or Netlify. Blocks H6.6, H6.10, H6.11.
- Booklet read link lifetime (Q27): still 5 minutes, recommended, not confirmed.
- GitHub default branch and branch protection: not changed in this part.
- Email provider: this part uses generic SMTP, so any provider works. Resend or another provider is still your choice.

## Deviations (be honest)

- Tests were written before the implementation for H6.1, H6.2 and H6.3. Each new test file was run first and failed for the right reason (ImportError or a missing header), then the code was written. Two tests needed a test-setup fix (a cookie name and an HTTPS base URL for `Secure` cookies); no assertion was weakened.
- `boto3` is a new runtime dependency (`backend/pyproject.toml`, `uv.lock`). It is imported only when `FILE_STORAGE=s3`.
- The phase is not complete. This record is the first part.
