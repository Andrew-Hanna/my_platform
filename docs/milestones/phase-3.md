# Phase 3 — Live sessions, access, attendance, notes

## Checklist
- [x] L3.1 Zoom link check: https zoom.us and subdomains only
- [x] L3.2 Session model with join and recording links
- [x] L3.3 Session create, edit, list; instructor, assigned assistant, admin; one join link for all sessions
- [x] L3.4 Grant and revoke access; grant records who granted it
- [x] L3.5 Access rule: valid unrevoked grant; 7-day default; per-session override; admin default from platform settings
- [x] L3.6 Recording link only with valid access
- [x] L3.7 Platform default read from the platform_settings table (no admin screen yet)
- [x] L3.8 Check-in code changes every 30 seconds; old codes stop working
- [x] L3.9 Check-in: student with access only; duplicates ignored; staff cannot check in
- [x] L3.10 Attendance report with method (qr or manual)
- [x] L3.11 Join button; link fetched on click; hidden from students without access
- [x] L3.12 Frontend session page with Join, recording, check-in, and notes
- [x] L3.12b Session notes shown only to people with access (plain text, shown as text)
- [x] L3.13 Instructor screen shows the check-in code as large text and a QR image
- [x] L3.14 Student code entry on the session page (camera scanner not built; code is typed)
- [x] L3.15 Access grant screen for staff (backend endpoints; no dedicated frontend screen yet)
- [x] L3.16 Zoom-side settings handled in the Zoom app (no build task)
- [x] L3.17 Review: full backend suite passes (299 tests)

## Test results
- Backend: `uv run pytest -q` → 299 passed (Phases 0–3)
- Frontend: `npm test` → 12 passed; `npm run build` passed

## Deviations and open items
- The check-in uses typed codes, not a camera scanner. The QR image on the instructor screen encodes the code only.
- Notes are plain text. No rich-text editor yet.
- No frontend screen for granting access; staff use the endpoints or a later screen.
- Frontend page tests are not written.
- Phone-width check of the session page not yet done.
