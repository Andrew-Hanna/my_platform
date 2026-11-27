# Phase 2 — Catalog and course authoring

## Checklist
- [x] C2.1 Categories: admin creates, lists publicly, deletes unused ones (409 if in use)
- [x] C2.2 Course model with slug (unique, numbered when taken)
- [x] C2.3 Create, update, assign assistants; permission rules enforced (owner, admin, assigned assistant)
- [x] C2.4 Section and lesson models with cascade delete
- [x] C2.5 Section and lesson create, rename, delete
- [x] C2.6 Reorder sections and lessons (every id exactly once)
- [x] C2.7 Lesson types: text, video link (https YouTube, Vimeo, Zoom only), file reference
- [x] C2.8 Publish needs a lesson and a cover; unpublish returns to draft
- [x] C2.9 Catalog: published only, search by title or short description, category filter
- [x] C2.10 Course page shows titles only to visitors; lesson content never leaves the server through the catalog
- [x] C2.11 Cover upload: PNG or JPEG, 2 MB max (413 above), served from /media/covers
- [x] C2.12 Frontend catalog page with search
- [x] C2.13 Frontend course page
- [x] C2.14 Frontend instructor course list and create form
- [x] C2.15 Frontend course editor: sections and lessons (add, rename, delete)
- [~] C2.16 Reorder by Up and Down buttons instead of drag and drop (drag and drop not built)
- [x] C2.17 Frontend lesson editor for text, video link, and file reference (plain text box for rich text)
- [ ] C2.18 Phone-width check of the editor and catalog pages — not yet done
- [x] A1.17d Assistant limited to assigned courses (tested)
- [x] A1.17f Teacher cannot change another teacher's course, sections, or lessons (tested)

## Test results
- Backend: `uv run pytest -q` → 195 passed (78 from Phases 0–1, 117 new)
- Frontend: `npm test` → 12 passed; `npm run build` → passed

## Process notes
- Tests were written first (117 failing) by a test agent, then the code was built.
- Two test-helper defects were found: a shared default description that matched every search, and a fixture default that read "Learn Python." Both were corrected by the test agent. No assertions were changed.
- The `apiSend` frontend helper was written before its tests (deviation). Its three tests were added afterwards and pass.
- The Phase 1 record was committed on the Phase 2 branch by mistake; it reaches `main` with this merge.

## Open items
- C2.16 drag and drop; C2.18 phone-width check.
- Frontend page tests are not written; only API helpers have unit tests.
