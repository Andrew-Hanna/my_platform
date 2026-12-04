# Phase 5b: Gaps left from Phase 5 (milestone record)

Branch: `phase-5b-admin-gaps`. Closes the open items in `phase-5.md`.

## Checklist

- [x] P5.10 Categories screen: list, add, rename (PATCH), delete. Delete of a category in use asks for a target category and moves its courses first (`DELETE /categories/{id}?move_to=`).
- [x] P5.11 Recording days per course: new `courses.access_days` (1–365 or blank). Admin-only, set on the admin courses screen. Access rule: session days, then course days, then platform default (7 unless changed).
- [x] Admin nav link to /admin, and a "View learner reports" link in the course editor.
- [ ] Still open from Phase 5: browser check and phone-width check of the Phase 5 screens; categories screen has no `I2` story sign-off until those checks run.

## Tests

- Backend: 28 new tests (`test_categories_admin.py` 11, `test_course_recording_days.py` 9, `test_admin_courses.py` 8). Full suite: `uv run pytest -q` → 586 passed, exit 0.
- Frontend: `AdminCategoriesPage.test.tsx` (4), `AdminCoursesPage.test.tsx` (4), navLinks (2 new). `npx vitest run` → 109 passed.
- `npm run lint` exit 0; prettier check passes; `npm run build` passes. `ruff check` and `ruff format --check` pass.

## Decisions

- Only admins can change a course's recording days. Owning instructors get 403 "Only admins can change recording days".
- A category's courses are moved (not blocked) only when the admin confirms a target with `move_to`.
- Admins now see an "Admin" link in the nav menu. The existing navLinks test for admins was updated to include it (intentional change to an expectation).
- Migration `e8b3d1f07a25` adds `courses.access_days`. Run `alembic upgrade head` on the database before deploying.

## Known limits

- The courses screen lists every course, including drafts, with no paging; fine for the current size, revisit at scale.
- No browser run or phone-width check yet for these screens.
