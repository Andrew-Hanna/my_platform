# Launch checklist

Tick an item only when it is done and checked. Items marked **owner: you** need an account, a decision, or a real person.
Status below is as of the Phase 6 hardening branch. See `docs/milestones/phase-6.md` for evidence.

## Security and privacy
- [x] Security headers and HSTS on HTTPS only (H6.3, tested)
- [x] CORS allowlist, no wildcard (H6.3, tested)
- [x] Secure session cookies when `SESSION_COOKIE_SECURE=true` (H6.3, tested)
- [x] Login, forgot-password and invite limits, per account and per IP (H6.4, tested)
- [x] Students can download their own data; admins can delete an account and its personal data (H6.7, tested)
- [ ] Scan the deployed site with a security header checker (**owner: you**, after deploy)
- [ ] Review the admin list of who can delete accounts and grant roles (**owner: you**)

## Email and storage
- [x] SMTP email adapter with clear failure messages (H6.1, tested)
- [ ] An invite email reaches a real inbox from the production sending domain (**owner: you**: provider account, credentials, DNS)
- [x] S3-compatible storage adapter; keys cannot escape the bucket (H6.2, tested)
- [ ] Upload and download work against the production bucket (**owner: you**: bucket and keys)

## Errors and monitoring
- [x] Backend error tracking, off without `SENTRY_DSN`, secrets removed before sending (H6.5, tested)
- [x] Browser error tracking, off without `VITE_SENTRY_DSN`, reset and invite tokens removed from URLs (H6.5, tested)
- [ ] A test error appears in the Sentry dashboard (**owner: you**: Sentry project and DSNs)

## Data and backups
- [x] Backup script writes a dump; restore check restores it into a new database (H6.6, run on the dev database)
- [ ] Scheduled daily backup on the hosting provider, with a restore test on production data copy (**owner: you**: hosting choice)

## Accessibility and phones
- [x] axe check on the login, forgot-password and reset screens: no critical or serious issues (H6.8, public screens only)
- [ ] axe check on the logged-in screens (catalog, player, instructor pages)
- [ ] Colour contrast checked by hand (not covered by the jsdom check)
- [ ] Phone check on a real device: catalog, player, exam, QR check-in (H6.9, **owner: you**)

## Deployment
- [ ] Backend deployed with managed PostgreSQL and HTTPS (H6.10, **owner: you**: hosting choice)
- [ ] Frontend deployed; `/api` rewritten to the backend, so the browser stays on one origin (H6.10)
- [ ] Domain and sending domain set up with SPF and DKIM (H6.11, **owner: you**)
- [ ] Production environment values set (see `.env.example`), with `APP_ENV=production`

## Guides and support
- [x] Guides for instructors, assistants and students in `docs/guides/` (H6.12)
- [ ] Guides reviewed by one real instructor and one student (**owner: you**)

## Beta and launch
- [ ] Beta with 10 to 20 students; feedback in one shared list (H6.13, **owner: you**)
- [ ] Beta feedback reviewed and blocking items fixed
- [ ] Final run-through of this checklist on production (H6.14)
