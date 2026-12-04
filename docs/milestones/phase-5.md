# Phase 5: Enrollment, progress, admin, and reports (milestone record)

Status: merged to `main` via PR #1 (branch `phase-5-learning-admin`). Follow-up work is recorded in `phase-5b.md` (categories, course recording days, admin courses list, admin nav link), the browser check below, and the bundle and lint section at the end.

## Scope built

- Enrollment: enroll and drop a free published course (P5.1, P5.2). Dropping keeps progress; re-enrolling reactivates the same row.
- Progress: lesson completion and last-viewed per enrollment; quiz lessons count only when passed; percent, completion, and next lesson (P5.3, P5.4).
- My courses with progress bars (P5.5, P5.7), course player with sidebar, next and previous, mark complete, and resume (P5.6).
- Admin user list with search, role filter, and pagination; role change with an audit row (P5.8, P5.9).
- Platform settings screen for recording access days and invite days (P5.10, partly; see gaps).
- Instructor summary and learner progress CSV with formula-injection protection (P5.12).
- Admin overview totals (P5.13).

## Checklist

- [x] P5.1 Enrollment model and migration `c3f81a6d9e42`
- [x] P5.2 Enroll and drop; second enroll is refused with "Already enrolled" (409)
- [x] P5.3 LessonProgress model; complete and viewed endpoints
- [x] P5.4 Progress rules; edge cases covered by tests (no required lessons, quiz pass, dropped enrollment)
- [x] P5.5 My courses endpoint (`GET /my/courses`)
- [x] P5.6 Course player (`/learn/:courseId`, `/learn/:courseId/lessons/:lessonId`)
- [x] P5.7 My courses page with progress bars
- [x] P5.8 Admin user list: search, role filter, pagination (max 100 per page)
- [x] P5.9 Role change, logged to `audit_log`; admins cannot change their own role
- [x] P5.10 Categories screen (built in Phase 5b: rename, reassign courses, delete with move). Platform settings screen: built (recording and invite days only)
- [x] P5.11 Recording days per course (built in Phase 5b: course `access_days`, admin courses list) and per session (built in the completion branch: "Recording days" field on each session in the instructor sessions page; blank uses the course default).
- [x] P5.12 Instructor summary and progress CSV
- [x] P5.13 Admin overview totals
- [x] P5.14 Review run (browser and phone width, see below). Story J1 and E3 timing were completed in the completion branch (see "Completion" below). A human walkthrough and the Excel check are still open.

## Completion (branch `phase-5-completion`)

Closes the gaps listed in the first version of this record.

- **Audit log screen:** `GET /admin/audit-log` (admin only, paginated, newest first, names the admin who acted). Screen at `/admin/audit`, linked from the admin overview. Shows role changes and settings changes.
- **Per-session recording days:** the backend already accepted `access_days` on `PATCH /sessions/:id`. The instructor sessions page now has a "Recording days" field and Save button per session. Blank clears to the course default.
- **Story J1, date range and charts:** `GET /courses/:id/reports/summary` and `progress.csv` accept `from` and `to` (inclusive, by enrollment date). The summary returns `by_day`, and the reports page shows a bar per day with a "No enrollments in this range" message when empty. The CSV link carries the same range. A backwards range returns 422 "Start date must be on or before end date".
- **Excel:** the progress CSV now starts with a UTF-8 byte order mark, so Excel reads non-ASCII names correctly. This changes the bytes of the CSV; the header row is unchanged. Test helpers strip the mark before parsing.
- **Story E3 timing:** measured with headless Chromium against the local dev servers (`completion-check.mjs` in the session scratchpad). A new lesson was added to the seeded course, the learner marked it complete, and the My courses bar was read after in-app navigation. Three runs: 173 ms, 165 ms, 168 ms from the click to the updated bar. This is a local measurement, so it does not include network latency. The target is under 1 second.
- **Walkthrough:** the same script checks seven things: the audit page shows settings changes; the admin overview links to it; a session's recording days persist after reload; a range with no enrollments shows the empty message; a range covering the enrollment shows bars; the CSV link carries the range; the CSV has the byte order mark. All seven passed. The script is automated, not a human walkthrough.

Tests added: 21 backend tests (`test_phase5_completion.py`, plus 3 updated assertions in `test_reports.py` for the new `by_day` key and the byte order mark), so backend is 607 passed. Frontend: 10 new tests in `AdminAuditPage.test.tsx`, `InstructorSessionsPage.test.tsx`, and `InstructorReportsPage.test.tsx`, so frontend is 119 passed.

Deviations: the backend tests were written before the code this time. The frontend tests were also written first and run failing before the implementation.

## Tests

- Backend: 179 new tests in `test_enrollment.py`, `test_progress.py`, `test_player.py`, `test_admin_users.py`, `test_admin_settings_overview.py`, `test_reports.py`, `test_quiz_enrollment_gate.py`, written by a test sub-agent from the API contract.
- Phase 4 quiz tests: 33 tests in `test_quizzes.py` failed once quizzes required enrollment. They were fixed by enrolling the student in the test setup (`build_quiz(..., enroll=student_client)` and `essay_quiz(..., enroll=...)`). No assertion was changed.
- Frontend: 26 new tests in 7 files (`MyCoursesPage`, `CoursePlayerPage`, `CoursePage` enroll cases, `AdminUsersPage`, `AdminSettingsPage`, `AdminOverviewPage`, `InstructorReportsPage`), also written by a test sub-agent.
- Full backend suite: `uv run pytest -q` → 558 passed (379 before Phase 5, 179 new).
- Frontend: `npx vitest run` → 97 passed (71 existing, 26 new). `npm run lint` exit 0 (existing fast-refresh warnings in `shared.tsx` only). `npx prettier --check` passes. `npm run build` passes.
- Backend: `ruff check` and `ruff format --check` pass on app, migrations, and tests.

## Deviations from the plan and process (be honest)

- **Order was not kept.** The backend services and routes were written before the test sub-agent's files landed. The tests were then run against the code, and 7 failures were fixed in the code (see below). So the backend tests verified the code; they did not drive it. The frontend pages were written after the frontend tests landed.
- **Tests fixed during the build:**
  - Staff enrolling got "You do not have permission to do this" instead of "Only learners can enroll". Fixed in the code.
  - Completing a quiz after passing returned 409. Fixed in the code: the 409 now applies only when the quiz is not passed.
  - `/my/courses` row `status` now means the enrollment status (`active`), as the tests specify.
- **Test helper bug, fixed in the test:** `MyCoursesPage.test.tsx` `progressBarFor` climbed to `<main>`, which contains every course title, so it always returned the first bar. It now stops at the nearest card that holds exactly one progress bar. The assertions are unchanged.
- **Quiz gating added (Phase 4 gap closed):** a learner who is not enrolled gets 403 "Enroll in this course to take this quiz" on the quiz view, start, and attempts list. Managers are not gated.
- **Staff cannot enroll** (403). Managers view a course without enrolling.
- **Lesson completion** of a quiz lesson is only possible by passing the quiz; the progress endpoint reads the quiz result from the existing attempt logic.
- **Unpublished courses** are hidden from learners (404), including enrolled learners after the course is unpublished (they disappear from My courses).
- **Role change takes effect on the next request** (roles are read per request from the database).
- **File lessons** return the instructor-entered reference as the body, as the contract says. Note: this is only the reference text the instructor typed; no storage keys are exposed.
- **Audit log** is written for role changes and settings changes. There is no screen to read it yet.
- **Settings inputs have no HTML min/max**, so the server's own validation message is shown (1–365 recording days, 1–30 invite days).
- **Course-level reports** are linked from the course editor ("View learner reports") and reachable at `/instructor/courses/:id/reports`.
- **Admin navigation:** the nav menu has an Admin link for admins (added in Phase 5b). The nav test was updated to include "My courses" for students (intentional).

## Gaps and not built

Still open after the completion branch:

- Tags (I2 tags part).
- Human walkthrough of each flow, and opening the progress CSV in Excel (the byte order mark is in place, but this has not been opened in Excel).
- Lesson locking by prerequisite (ENR-6, P1) and per-lesson last position (only last viewed time is stored).
- Unenroll confirmation and enrollment by invite code (ENR-8) are not built.
- Certificates, discussions, announcements, notifications: not in this phase.
- The learner CSV exports only the learners' own progress fields; it has no quiz scores (per-question breakdown is not in scope).

## Open decisions (not changed in this phase)

- Hosting provider (PROJECT_PLAN section 5 lists Render, Railway, or Fly.io for the backend, Vercel or Netlify for the frontend). Not decided here.
- Booklet read link lifetime (Q27): still 5 minutes, recommended but not confirmed.
- GitHub default branch and branch protection: not changed in this phase.

## Test results

- Backend: `uv run pytest -q` → 558 passed, exit 0.
- Frontend: `npx vitest run` → 97 passed.

## Browser and phone-width check (run after the merge of PR #2)

Run against the local `lms` database with dummy data, using headless Chromium (Playwright).
Chrome extension was not connected, so the check used the Playwright browser directly.

- Learner: My courses (1280 and 390 px) and the course player (1280 and 390 px): render, no page-level horizontal scroll.
- Admin: overview, users, settings, categories, courses (1280 px): render with the expected labels.
- Admin users at 390 px: the table was wider than the screen and pushed the whole page sideways. Fixed: the page is now sized to the viewport and the table scrolls inside its own container. Re-checked: no page-level overflow.
- Instructor reports (1280 px): numbers render. CSV endpoint returns 200, `text/csv`, `attachment`, and the expected header row and values.
- Console: each page load logs two 401 responses (before sign-in and on the first session check). Not traced yet; expected from the auth check, not a Phase 5 bug.
- Not checked: a human walkthrough of each flow, and E3 timing (progress update within one second).

## Bundle size and lint cleanup (branch `bundle-size-and-lint`)

- Main JavaScript bundle: 764 kB (229 kB gzipped) → 260 kB (82 kB gzipped). All 26 pages now load on demand behind a Suspense fallback. Booklet page (PDF.js) is 445 kB and loads only there.
- The "chunks larger than 500 kB" build warning is gone.
- Lint warnings: 5 → 2. Shared style helpers moved to `frontend/src/pages/styles.ts` so `shared.tsx` exports only components. Remaining: `CatalogPage.tsx` (set state in an effect) and `auth.tsx` (hook exported beside a component).
- Checks: `npm run lint` exit 0; prettier passes; `npx vitest run` 109 passed; `npm run build` passes with no chunk-size warning.
