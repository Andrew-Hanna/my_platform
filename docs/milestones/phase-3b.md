# Phase 3b: Booklets (milestone record)

Status: built and tested locally on branch `phase-3b-booklets`.

## Checklist against BK-1 to BK-6

- [x] BK-1 Booklet with title, description, ordered units (B3b.1)
- [x] BK-2 Instructor or assistant uploads one PDF per unit (B3b.3)
- [x] BK-3 Online viewer with no download or print control; attachment disposition never sent (B3b.5, B3b.6)
- [x] BK-4 Files stored under private keys; viewer links expire after 300 seconds and check access again on every fetch (B3b.2, B3b.5)
- [x] BK-5 Access granted per booklet by owner, assigned assistant, or admin (B3b.4, BK-5 tests)
- [ ] BK-6 Price per booklet: suspended, not built (as planned)

## Tests

- Backend: `tests/test_booklets.py`, 31 tests (written first by a test agent, then the code was written against them).
- Full backend suite: see the final run noted below (the 31 booklet tests are included).
- Frontend: `BookletCatalogPage.test.tsx`, `BookletReadPage.test.tsx`, `InstructorBookletsPage.test.tsx` (12 tests, written first by a test agent).
- Migration `a7d2e9b41c60` applied, rolled back, and re-applied on a scratch database; `alembic check` reports no drift.

## Decisions and deviations

- Q27 (5-minute read link) is used as recommended. It is not yet confirmed.
- Viewer uses PDF.js (`pdfjs-dist` 6.5.438, pinned) and draws each page to a canvas. Download and print are not offered. A determined user can still take screenshots (Q22 accepts that).
- Read links are HMAC-signed with a domain-separated key derived from `CHECKIN_SECRET`. A separate secret is planned for production.
- `access_grants.session_id` and `expires_at` are now nullable so one table serves both live sessions and booklets.
- Phase 2 and 3 pages (catalog, course, instructor courses, sessions) were built but not wired into the router. They are wired in this phase.
- Assistants and students are added by user ID in the instructor screen (no search yet).
