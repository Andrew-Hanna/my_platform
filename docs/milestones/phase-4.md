# Phase 4: Assessments (milestone record)

Status: built and tested locally on branch `phase-4-assessments`.

## Checklist against Q4.1 to Q4.15

- [x] Q4.1 Quiz settings (pass mark, attempt limit, show answers, time limit) on a quiz lesson
- [x] Q4.2 Questions and options; types single, multiple, true_false, essay; points
- [x] Q4.3 Quiz and question CRUD for managers, with clear validation messages
- [x] Q4.4 Start an attempt; a second start returns the open attempt; deadline from the time limit
- [x] Q4.5 Answers and submit are refused after the deadline; an attempt past its deadline is finalized on read
- [x] Q4.6 Auto-grading for single, multiple (all correct required), and true or false
- [x] Q4.7 Attempt limit; best percent across attempts
- [x] Q4.8 Essay answers as text or as a PDF or image upload (other types refused, size limited)
- [x] Q4.9 Manual grading with range check; grader recorded
- [x] Q4.10 Result: partial until every essay is graded; passed or failed after
- [x] Q4.11 Quiz builder (settings, questions, options, delete)
- [x] Q4.12 Exam page with countdown from the server deadline; warning in the last minute
- [x] Q4.13 Essay answer box with text or file upload; file name shown
- [x] Q4.14 Grading page for essays; grades and feedback saved
- [x] Q4.15 Student result page showing passed, not passed, or waiting for grading

## Tests

- Backend: `tests/test_quizzes.py`, 49 tests, written first by a test agent. Full backend suite: 379 passed.
- Frontend: `ExamPage.test.tsx` (12), `QuizBuilderPage.test.tsx` (7), `QuizGradingPage.test.tsx` (6), written first by a test agent. All frontend tests: 55 passed.
- Migration `7325015a4e71` applied, rolled back, and re-applied on a scratch database; `alembic check` reports no drift.
- Build, lint and Prettier pass.

## Decisions and gaps

- A quiz is a lesson of type `quiz`. Its settings and questions are managed through `/lessons/{id}/quiz`.
- Students can take a quiz when its course is published. Enrollment and course access come in Phase 5, so there is no per-student gating yet.
- The exam timer counts down on the browser clock but is shown from the server deadline. The server refuses late answers and submits, so a changed browser clock cannot extend the time.
- `show_answers` is saved and returned, but the exam page does not yet show correct answers after submit.
- No question bank (ASM-7 is P2) and no rich-text editor for essays.
- Essay file storage uses the same private `FileStorage` as booklets. Essay files have no viewer screen yet; graders see the file name only.
