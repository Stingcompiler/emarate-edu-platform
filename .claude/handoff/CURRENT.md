# Handoff — the department is a container; coordination by programme — 2026-11-13

Older rounds: `.claude/handoff/archive/2026-10-24_to_2026-11-02.md`, `.claude/handoff/archive/2026-11-04_to_2026-11-08.md`
(own name, pick-one control, self-registration, roles audit, levels and semesters, first November review).

## State

- **Review round, December 2026 (owner, 2026-12-25: «fix all of them then push , merge , deploy , never wait my input»)** — in batches, one branch and one PR each. The list and its order are local: `Claude outputs/checklist-review/RESULTS.md` (never in the repo).
  - Batch 1 (#400, merged), branch `fix/visitor-invitation-coursework`: a contact is found by its email, or by a phone known alone (`uniq_contact_phone_alone`); `Contact.name_from_email` keeps a guessed name out of an application; a corrected email moves the account's invitation (`accounts.services._invitation_follows`); a verified applicant has their own limit (`contacts.visitor.VisitorThrottle`, 240/minute per contact); an assignment is linked only to a lecture of its own course. Tests: `backend/tests/permissions/test_owners_2026_12_25.py`, `accounts/tests/test_shared_network_limits.py`.
  - Batch 2 (#401, merged), branch `fix/roles-and-reach` (docs/roles-matrix.md, last section): a revoked role ends what came with it (`DepartmentMembership.objects.standing()`, `admissions/inquiries.services.release`); enrolment asks `enrollment.manage` of the student too; nobody assigns themself; a closed term takes nothing new (`Term.is_closed`; the system admin may); a case's internal text is for `cases.manage`, in the case and in the log (`audit.views._hidden_from`); one rule for hidden results (`results.services.visible_to_students`); a picture in use is not deleted. Tests: `tests/permissions/test_reach_2026_12_25.py`, `test_case_notes.py`, `academic/tests/test_closed_term.py`.
  - Batch 3 (#402, merged), branch `fix/exams-and-results` (docs/roles-matrix.md, last section): `exams.services.is_over` decides when the correct answers show and when a TA who studies the course opens its exam (`require_questions`); `_check_published` keeps the window and the pass mark of a published exam; `results.models.scale_problem` (the lowest band is F); the cumulative average covers every released term; the results search groups by student. Tests: `exams/tests/test_before_it_is_over.py`, `results/tests/test_failing_band.py`.
  - Batch 4 (#403, merged), branch `fix/mail-and-service`: all mail goes through the queue (`notifications.services.queue_email`, `Outbox.expires_at`), and the admin sees and resends what did not arrive (`/api/v1/failed-emails`, `FailedMail.tsx`); the worker leaves a mark every minute (`core/worker.py`, `/api/public/health/all`, read by `scripts/ops/healthcheck.sh`); the log is exported whole; one clock for every page, the college's (`lib/time.ts`: use `ZONE`, `toWall`, `fromWall`, `dayOf`, never `getHours`/`setHours`); passport or residence number in the ready-made form (a published form does not change by itself: the college republishes it); Arabic digits (`lib/digits.ts`); `useOnce` for writes that must happen once; `core.middleware.BodyLimitMiddleware`; a platform left closed after a restore stays closed without Redis (`.platform-closed`). Tests: `core/tests/test_service_2026_12_25.py`, `test_worker_watch.py`, `notifications/tests/test_failed_mail.py`, `e2e/tests/abroad.spec.ts`.
  - Batch 5 (#404, merged), branch `fix/structure-apply-seats`: the first department brings the college (`organization.services.the_college`); `/system/structure` says each refusal beside its own button; the application's step is in the address (`?app=…&step=4`), so the browser's back goes one step back; enrolling and withdrawing one student from their record (`components/EnrollCourse.tsx`); seats taken shown before accepting (`admissions.services.seats_taken`, a warning only); sqlparse, pnpm and domutils raised. Argon2 passwords can be read, new ones stay PBKDF2: making Argon2 the first hasher has no way back, so it waits for the owner. Tests: `organization/tests/test_new_installation.py`, `admissions/tests/test_intake_rules.py`, `e2e/tests/last-round.spec.ts`.
  - After it, #405 (merged), branch `fix/assign-teacher`: `/department/courses` assigns through a dialog (`components/AssignInstructor.tsx`) listing everyone who holds the role, the programme's staff first (`GET /offerings/{id}/candidates`, courses.manage); someone from outside joins the programme in the same step (`join` on `POST …/instructors`). Before, the list held only the programme's staff and opened empty for a new programme. Taking someone off asks first. Tests: `academic/tests/test_instructor_candidates.py`, `e2e/tests/assign-teacher.spec.ts`.
  - Then branch `fix/edit-course`: the pencil on `/department/courses` opens a dialog (`components/EditCourse.tsx`) instead of a row whose fields lay over each other from 1280 px; refusals show under their field, the English name can be corrected, the semesters follow the programme's levels. Test: `e2e/tests/edit-course.spec.ts`.
  - **Left for the college or the owner:** the privacy page's text; republishing the application form so that passports appear in it; the choice of the first password hasher.
  - Branch `feat/remove-years-terms`: `/system/structure` lists the years with their terms under them, each with a delete button for the system admin. The server refuses the current one and one in use, naming what stands on it (`academic.services.refuse_removing`): promotions and a student's term of admission would otherwise have gone silently. Tests: `academic/tests/test_remove_years_terms.py`, `e2e/tests/remove-years-terms.spec.ts`.
  - Branch `feat/my-courses-filters` (owner, 2026-12-28): (1) «موادي» has the filters «التخصص» and «الفصل الدراسي» (`CourseFilters.tsx`, shared with `CoursePick`, kept in the address), always there for who teaches several courses; each card says its programme and semester. (2) «انضمام» of a live session is the meeting's own link everywhere (`lib/live.ts`, `Go.tsx`): before, the banner and the day's agenda led to `/live`, and its button opened a blank tab a script sent on, which phones do not hand to the Zoom/Meet app. The API sends `open_url` (who `/join` would answer, at that time) and `opens_at`; `check_link` takes the provider from the link and refuses a provider's home page. The form reads the link out of a pasted invitation. Not done: no page edits or cancels a session (the API can).
  - Merged and live (#412), `feat/pick-course-filters` (owner, 2026-12-28): the course field of a new lecture, assignment, live session, exam and announcement is one component, `CoursePick.tsx`: every course shows its programme, plan semester, tracks, section and students, with the filters «التخصص» and «الفصل الدراسي» (each shown when it has more than one choice). `/me/courses` sends `program_id, program_name, level, semester, tracks`. In a new announcement the courses are one choice, «طلاب مادة محددة». `/notifications/new` keeps its own list, without programme and semester.
  - Merged and live (#411), `feat/exam-results-hidden` (owner, 2026-12-26; docs/roles-matrix.md, last section): a student never sees an online exam's result, answers or a notice of it. `GET /exam-attempts/{id}/receipt` (page `/exam-attempts/:id/submitted`, `ExamReceipt.tsx`) says it was handed in; `/result` and `/exams/{id}/release` are gone, and so is the teacher's choice. The columns `result_visibility`, `show_answers`, `results_released` stay in the table, unused. The section is named «الاختبارات والامتحانات». Final results (`/results`) are as before.
  - Branch `feat/teacher-create` (on top of `feat/remove-years-terms`): a new lecture takes its course and its resources in one form, saved together (a failed upload leaves a draft that the next save finishes); the overview's four buttons, and the forms for an assignment, a live session and an announcement, never choose a course by themselves (`components/CoursePick.tsx`; `?offering=` from a course's page); years and terms use `components/DateField.tsx` (day, month by name, year), because the browser's own date field follows the browser's language. Tests: `e2e/tests/teacher-create.spec.ts`, `DateField.test.tsx`.
  - #409 (merged), branch `feat/date-fields`: every date and hour of the portal is taken with `components/DateField.tsx` (`kind` date, datetime or time; hour with ص/م, 24-hour typing is understood), the applicant's birth date included; never add an `<input type="date">`. A half-filled optional date blocks saving instead of being saved as none. Tests: `e2e/tests/date-fields.spec.ts`; e2e fills them with `fillDate`.
  - Merged and live (#410), `feat/email-template`: the new look of every email (`notifications/templates/emails/message.html`): navy header with the college's logo and name, a panel for the code with its time limit, «السبب» in a marked note, «إن لم تكن أنت…» under a line, full-width button on a phone. Senders still write plain text; `notifications/mail.py` (`layout`) reads the parts. The logo is loaded from `PORTAL_BASE_URL/api/public/portal-icon/192.png` (site settings). Tests: `notifications/tests/test_mail.py`.
- **A programme's courses from a file (owner, 2026-12-25, «توصياتك»)** — merged as #399, live 2026-12-25.
  - `/programs/:id` → «استيراد المواد من ملف» (`components/ImportCourses.tsx`), for `courses.manage` in scope.
  - `POST /api/v1/courses/import` (`academic/importer.py`): the file alone gives the preview; the same file with the preview's `digest` applies it, or 409 `plan_changed`. Nothing is stored in between; each course has its audit entry.
  - The students' and results' imports now also answer a broken Excel file with a message.
- **Opening courses the plan already has (owner, 2026-12-25, «توصياتك»)** — merged as #398, live 2026-12-25.
  - `/department/courses` has «فتح مواد من الخطة» (`routes/department/OpenFromPlan.tsx`): the term's courses not open yet, chosen together; «كل مواد الخطة» for a second section. The section letter is the next free one (`lib/sections.ts`).
  - «مادة جديدة» recognises a code the programme has and offers to open that course.
  - Removing a course from a term no longer deletes it from the plan; the plan list has its own delete.
- **Sign-in from one network (owner, 2026-12-25, «توصياتك»)** — merged as #397, live 2026-12-25.
  - `login` is 60 a minute per address (was 10): enough for a lab. Do not raise it further without measuring a password check on the server first.
  - `session` (600/minute per address) covers the CSRF cookie and the token's renewal; `password_check` (10/minute per user) covers typing one's own password again (change, backups, deletions), which used the sign-in limit.
  - The sign-in page tells a busy network from a locked account, and a server fault or a lost connection from a wrong password.
- **Sign-up keeps going (owner, 2026-12-24, «نعم»)** — merged as #396, live 2026-12-25.
  - The per-address limit of 20 code requests an hour stopped the seventh student of a lab: `otp_ip` is 600 now. Details that match no student have their own limit (`registration_miss` 120/hour, only misses counted), identity reports keep 20. The page's own reads use `public_read`.
  - `/register` goes on where it stopped after a reload or a trip to the email (`lib/registration.ts`: this tab only, 30 minutes, never the code or the password), with «البدء من جديد» for the next student on the device.
  - The code step shows the server's own reason (it said «الرمز غير صحيح» for everything), a lost connection frees the button, and a refused resend stays at the code.
  - Tests: `accounts/tests/test_shared_network_limits.py`, `e2e/tests/registration.spec.ts`. When another project holds :8001/:5174, run e2e with `E2E_API_PORT`, `E2E_PORTAL_PORT` and `E2E_SITE_PORT`.
  - The market study and the list of project problems (2026-12-24) are local: `Claude outputs/market-study/REPORT.md`. Next from it: opening an existing course in a term, importing a programme's courses.
- **UX audit, first round: lost work, false «nothing here», lost searches (owner, 2026-12-23, «اصلح»)** — merged as #395, live 2026-12-23. The report is local: `Claude outputs/ux-audit/REPORT.md` (20 notes, U1–U20); this round is U1–U3.
  - Unsaved work: `LeaveGuard` (one router blocker, at the root route in `main.tsx`) and `useUnsavedChanges()` in every form, several on a page allowed. A new form with text calls it. A student's written answer is kept on the device until handed in (`localDraft`, per person).
  - Lists: `lib/kept.ts` — `useKept`, `useKeptNumber`, `useKeptPage` (in the address) and `useKeptText` (a typed search: in the history entry, never in the address, it names people). Use them instead of `useState` for a list's filters. The page's own «back» returns to the list as it was left (`stepsBackTo`).
  - Empty lists: wrap the empty text in `<WhenEmpty of={query}>`; figures use `num(undefined)` = «—» and `counted(title, n)`, never `?? 0`.
  - Tests: `lib/kept.test.tsx`, `components/WhenEmpty.test.tsx`, `e2e/tests/lost-work.spec.ts`.
  - **Next:** U4 (the phone's «المزيد»), U6, U7, U8, then the rest of the report.
- **Tracks inside a programme (owner, 2026-12-23, his guide `program-branching.md` and four answers)** — #392, merged 2026-12-23 (`c3f4c30`), brought from the owner's METC repo (its #49) and fitted here. Any programme branches from its own semester; for now «العلوم الإدارية» (BHADS) and «نظم معلومات متخصصة» (B SIS) will, both from semester 5; the diplomas stand alone.
  - One rule everywhere: `academic.models.for_track` (common courses + the student's track; none decided → common only). Used by `bulk_enroll`, `placement.enroll_in_place`/`follow_courses`, `results.plan_progress`. Wish and decision: `students/tracks.py`. Decided by `students.manage`; no automatic condition, the average is shown.
  - Screens: `ProgramTracks` inside «تعديل البرنامج» (/system/structure), `TrackPick` in the course forms, `TrackWish` (student's Today and Me), `/students/tracks`, the public programme page. Tests: `backend/tests/permissions/test_programme_tracks.py`, `e2e/tests/programme-tracks.spec.ts`.
  - **Order on production (the owner's, in the portal):** the start semester → the tracks → each course's tracks → the students already past the start → only then bulk enrolment.
  - **Writing to one track** — #393, merged 2026-12-23 (`f7b7198`): a notification audience `{"type": "program", "ids": [one], "track": id}` and an announcement scope `track` (students only). Whoever may address the programme may address its tracks. Live sessions need nothing: the portal schedules them by course, so they reach the enrolled students; the API's programme+level session has no screen.
  - A stopped course (`Course.is_active` off) is left out of the public plan too (#394, live).
  - **Next:** the owner enters the tracks of the two programmes in the portal; then the remaining questions of the local report.
- **«بلاغ غش» on the exam monitor (2026-12-23)** — #391, merged. The screen docs/03 §3.14, docs/07 and the board name and the portal lacked: `Report` in `routes/exams/ExamMonitor.tsx`, on one attempt, with the state of a report already sent. Who only follows an exam (academic affairs) no longer gets the panel of actions there. The outcome notice opens the monitor. **Next:** the remaining questions of the local report.
- **Six missing notices (owner, 2026-12-23, «نعم»)** — #390, branch `feat/six-notices`, merged 2026-12-23 (`4566d49`). All in `notifications/events.py`, listed in docs/03 §8 (version 2.9):
  - `student_suspension` (the student: portal and email, never push, without the reason) and `student_matter(registrar=True)` (the head registrar); `correction_requested`, `correction_decided`; `misconduct_resolved`; `role_granted` (not for a new account: its invitation says so); `acknowledgement_asked` (suspended students); `inquiries.services._handlers` (the head registrar for a department with no registrar).
  - Tests: the end of `backend/notifications/tests/test_missing_notices.py`.
  - The owner answered question 1 of the local report: no change. **Next:** its remaining questions.
- **Audit, low-severity round and the suspension screen (owner, 2026-12-23, «نعم»)** — #389, branch `fix/low-round`, merged and deployed 2026-12-23 02:23 (`e5c8a67`). With it all 52 gaps of the audit are closed; what is left of it is the owner's questions (local report, section 4).
  - The student's record has «إيقاف الطالب» and «رفع الإيقاف» with a reason (`StatusChange` in `routes/registrar/StudentRecord.tsx`), for whoever holds `students.status`.
  - `ScopedModelViewSet.require_scope` is asked by `academic.serializers._in_scope` in the field validators, before any «already taken» answer: use it for a new scoped serializer with a unique code.
  - Lists of live sessions, inquiries and misconduct reports answer 403 to roles with no right to them (rows in `test_permission_matrix.py`).
  - `/deletion-requests?decidable=1` = what the reader may decide; `/users` rows carry `can.edit_profile`; `PublicNewsSerializer` leaves a draft event unnamed; due reminders reach active students only.
  - Portal: `programmeOnly(me)` and `homeBack(me)` in `lib/auth.tsx` say «البرنامج» to a programme's head and supervisor. A capability without an Arabic name on «الأدوار والصلاحيات» fails a test.
  - Tests: `backend/core/tests/test_review_2026_12_23.py`.
- **Three owner decisions (2026-12-23, «نعم»)** — #388, branch `fix/owner-decisions`, merged and deployed 2026-12-23 01:27 (`1fda436`). They close the medium round.
  - `students.finish` (new matrix row; system admins and head registrar): `POST /students/{id}/finish` with `graduated`, `withdrawn` or `active` (undo) and a reason; buttons on the student's record. A suspended student is reinstated by student affairs first; a record whose account moved on stays closed. Tests: `backend/students/tests/test_finish.py`.
  - Every role of a system admin's account is changed by a system admin only: `accounts.services.may_change_roles`, `can.change_roles` on `/users`.
  - `ta_can_notify` is given where `ta_can_grade` is: `POST /offerings/{id}/ta-announcing`, on the course page and in «المواد».
- **Audit, medium-severity round (owner, 2026-12-22, «اصلحها»)** — three PRs merged and deployed 2026-12-23 00:19 (`40785cd`); two gaps wait for the owner's decision (local report, section 4, decisions 3 and 6). After it: the low ones.
  - Batch 1, #385, branch `fix/medium-permissions-privacy`: `POST /offerings/{id}/ta-grading` and the switch on the course page; `exams.services.require_readable`; `PublicAnnouncementSerializer`; the public intake answers while it accepts only. Tests: `backend/academic/tests/test_ta_grading.py`.
  - Batch 2, #386, branch `fix/medium-numbers-and-notices`: `reports.metrics.current_term()` = current, else the last begun; a combined department + programme report; `content.services.department_q`/`may_delete_announcement` and the field `can_delete`; events `exam_graded`, `exam_results_released`; `useMyWork` (this term's work). Tests: `backend/reports/tests/test_same_numbers_everywhere.py`.
  - Batch 3, #387, branch `fix/medium-links-and-buttons`: `mayOpen(me, path)` in `lib/access.ts` answers from `ROUTE_ACCESS`; `PortalShell` sends a reader who may not open `back` to the home page; `isBuiltPath` reads `ROUTE_ACCESS` (no second list); `/users` rows carry `can` (`set_active`, `reset_password`), read by the page and the write from one rule in `accounts.services`; `useScopeDepartments(capability)`; the department menu gained applications, records, cases and regulations (appended, D20). Tests: `lib/access.test.ts`, `lib/nav.test.ts`, `accounts/tests/test_accounts.py`.
  - To check every page as every role again: the crawler in the local `Claude outputs/audit-roles-data/evidence/d-ui-after/` (30 accounts, ~8 min), then `analyse.py`.
- **Dependency alerts (owner, 2026-12-22, «yes»)** — merged (#384) and deployed 2026-12-22 13:39. The live site ran Django 6.1.4, the fixed release: GitHub's 31 Django alerts came from two frozen lists in `docs/qa/evidence/*/baseline/`, now `python-packages.list` (`scripts/qa/run.sh` writes that name too; never commit an evidence `requirements.txt`). Overrides in `pnpm-workspace.yaml`: vite 8.3.8, css-what 8.1.0, semver 7.8.6, parse5 8.1.1. `pnpm audit` is clean; `pip-audit` lists only pillow CVE-2026-137940 (no fixed release yet; it is in `ImageMath`, which we do not use): update pillow when one appears.
- **Audit, high-severity round (owner, 2026-12-22, «yes»)** — merged in four PRs (#380, #381, #382, #383) and deployed 2026-12-22 12:06. All 14 high-severity gaps of the audit are closed; the medium and low ones and the owner's questions stay in the local report.
  - Batch 1, branch `fix/first-sign-in-and-review-notes`: `accounts.authentication.refuse_temporary_password` answers 403 `password_change_required` on every endpoint but `GET /me`, sign-in and change-password (the Django admin too, `accounts/admin_site.py`); an applicant reads the note of a document request and of a refusal only; department and programme readers get no review notes. Tests: `backend/tests/permissions/test_first_sign_in_and_notes.py`.
  - Batch 2, branch `fix/right-numbers`: `everyPage()` in `apps/portal/src/lib/api.ts` reads a whole list page by page; use it, never one page of 100, when a screen groups or counts a list (search and import previews still show their first 100). `reports/metrics.py`: hand-in rate = due work of students still enrolled; `teacher_rows(department_id=…)` = that department's people and courses only, whoever asks; late inquiries = unanswered ones of the registrar's departments. Regulation acknowledgements count active students. Home counters come from the server's `count`. Tests: `backend/reports/tests/test_right_numbers.py`, `lib/api.test.ts`.
  - Batch 3, branch `fix/notices-that-were-missing`: a session, assignment or exam moved after publishing is announced and reminded again (`notifications.services.moved`, `renew_reminder`); the department manager and programme head hear of a cheating case, its decision and a suspension, in the portal only (`events.student_matter`); a changed decision of a published case reaches the student, and a case is not published before its decision (409 `undecided`); a visitor's reply reopens a resolved inquiry and reaches its handlers (`inquiries.services.visitor_reply`); an applicant's message reaches the department's registrars before anyone takes the application. Tests: `backend/notifications/tests/test_missing_notices.py`.
  - Batch 4, branch `feat/menu-of-every-role`: the menu holds the pages of every role (`navFor` joins `departmentNav`, `staffNav`, `studentNav`; the leading role's menu keeps its order, each page once). A teacher or TA who studies has the student's day at `/` and the teaching day at `/teaching`. Work is asked for by course, not by person: the API's `assignments[].studied`, and `exams[].my_attempts` is null in a course the caller does not study. Tests: `lib/nav.test.ts`, `backend/learning/tests/test_studying_and_working.py`.
- **Access hardening (owner, 2026-12-22, «ابدا»)** — merged (#379) and deployed 2026-12-22 04:16. Five rules from the roles and data audit of 2026-12-21. The audit's report is local only, in `Claude outputs/audit-roles-data/REPORT.md`: **never copy its open items into git, a PR or an issue (public repo)**.
  - `rbac.teaching(user)` is the one way to ask which courses someone acts on: assignments whose role they still hold. Revoking teacher/TA also deletes their open assignments (audited).
  - `accounts.services.may_disable`: an identity report disables the account only if the decider may; a staff account otherwise loses the student record only.
  - After publishing, a TA changes an exam's name and description only (`exams.services.save_exam`).
  - Applications: `ApplicationSearch` and a named `ordering_fields`.
  - `files.access.Policy.owned`: only photos and a student's submission stay open to their uploader.
  - Tests: `backend/tests/permissions/test_access_ends.py`.
  - **Next:** the report's remaining findings in severity order, then the owner's 24 questions (its section 4).
- **Owner decisions done and deployed (2026-12-16/17, «excute your recomendations» and what followed)**: main is at 5cbe1e5, deployed at 2026-12-17 00:06; health 200 (`/api/public/health`), and api, worker, worker-heavy and beat are active.
  - Owner decisions in FIX_REPORT §4:
    - #365: server ops (heavy queue and worker, backup before migrate, graceful reload, exam-wait, installed release).
    - #366: academic rules (L1-009, L3-003, L3-004).
    - #367: Redis-down resilience and the grading queue (L2-001, L5-003).
    - #368: UI polish (L4-002/005/006/010).
  - Left for the owner: L3-005, L3-007, the rest of L4-004, L4-009, and the §5 proposals. Branch protection was not enabled: it is a repository setting and would block self-merge.
  - **#369**: one header everywhere. `packages/ui/src/site-header.css` and `site-nav.ts` are shared by the site's `SiteHeader.astro` and the portal's `VisitorNav.tsx`. The sign-in page was redesigned after the owner's METC reference: `AuthLayout` has a blue band, a card on a lighter panel, a ridge line, and `ApplicantsWay`.
  - **#370**: a browser tab opens light, not the device's dark; the installed app still opens warm, and «النظام» stays a choice in Settings.
  - **#372**: CI pulls `public.ecr.aws/docker/library/postgres:16`, because Docker Hub answered 429 and blocked every PR plus main's deploy on 2026-12-16.
  - **#371** (owner said yes, merged and deployed 2026-12-17 00:36): the `AuthLayout` screens have no header and one «العودة إلى موقع الكلية» at the top, plus the new prop `applicants`. Checked live at 390 and 1280.
  - **Owner's answers on the last four decisions (2026-12-17, «1,NO,2,N0,3-YES,4-YES")**:
    - **L3-005 no:** fill-in-the-blank matching stays as it is.
    - **L3-007 no:** capacity is shown, not enforced. Recorded in #374.
    - **L4-004 yes (#375):**
      - `rounded-2xl`/`3xl` became `rounded-lg` on cards and dialogs, `rounded-md` inside them.
      - Bare `rounded` became `sm` or `md`.
      - The site's cards now use `card-soft`.
      - `lint-ui.sh` now bans xl/2xl/3xl and bare `rounded`.
    - **L4-009 yes (#376):**
      - The glossary is in docs/06 §8.1: «المادة» in the interface; «المقرر» only on the printed transcript; «تسجيل الخروج»; «إعادة المحاولة».
      - The results importer accepts both column names.
    - **Not changed:** «الدخول» vs «تسجيل الدخول» on links is a mix, so it is the owner's call if he wants it.
  - **Known, not fixed:** a results file exported by the portal can't be re-imported. The importer reads the course-name column as the code; this predates #376 and is offered as a separate task.
  - **For the METC project:** the plan is in `Claude outputs/metc-one-term-plan.md` (not in git); the owner applies it there himself.
- **Autonomous review, fix and delivery (owner's pasted prompt, 2026-12-16)**: branch `review/auto-2026-12-16`. All the documents are in `docs/review/`:
  - `STATUS.md` is the resume file: phases and baseline.
  - `BUSINESS_LOGIC.md`, `REVIEW_REPORT.md` (57 findings in 6 levels), `SYSTEM_DESIGN.md`, `DESIGN_SYSTEM.md`.
  - `FIX_REPORT.md`: 31 fixed (one commit each, `git log --grep L1-001`), 0 reverted, 16 owner decisions, 10 proposals.
  - Backend: 3756 passed and 7 skipped on SQLite; Django is now 6.1.4.
  - Only migration: `audit.0004_newest_first_index` (index only).
  - Phase 5, delivery, follows the prompt:
    1. Push.
    2. Tag `pre-review-2026-12-16` on main's old head `aefa320`.
    3. Open a PR to main and merge it with `--merge` once CI is green.
    4. Take a server backup before the merge (project method: `ecst-backup.service` / `backup_database`).
    5. Autodeploy, then health check. Revert the merge via PR on failure.
  - **Next:** the owner's decisions in FIX_REPORT §4 (L1-009, L2-001/003/006/012/013, L3-003/004/005/007, L4-002/004/005/006/009/010, L5-003).

- **«مدير الفعاليات» folded into «مدير الموقع» (owner, 2026-12-16, «yes» to deleting the role)** — branch `feat/merge-events-into-site`. `Role.EVENTS_MANAGER` removed; migration `accounts/0015` turns every events-manager assignment into site manager (one who held both keeps one); production had nobody in either role (read-only count). Matrix: EVT column gone, site manager's `roles.grant` now `-` (it granted only the events manager), decision recorded at the end of `docs/roles-matrix.md`; parser width now follows the role list. Removed the events-only news/media restrictions (no role reaches them: every events/news holder also has `content.manage`). Demo: `events@` no longer seeded (existing dev DBs: migrated to site manager); e2e password-reset now targets `program.supervisor@` (no other spec signs in with it). docs/03 §3.12–3.13, §6 and the summary table, docs/07 §2.13 updated.
- **Students list: account filter (owner, 2026-12-16, «who activated and who did not»)** — branch `feat/students-account-filter`. `/api/v1/students?has_account=true|false` (`StudentRecordFilter` in `students/views.py`; same endpoint, so no permission-matrix row), a third chip row «كل الحسابات · مفعّل n · لم يفعّل n» on `/students`, counts follow the other filters; «تحديد كل نتائج التصفية» respects it. Test `test_records_filter_by_whether_the_account_is_made`. Local Postgres on 5432 is not ours (no role) — Postgres tests left to CI.
- **Site navbar redesign (owner, 2026-12-16, «redesign the navbar … most modern design»)** — branch `feat/site-navbar`; header moved out of `Base.astro` into `components/SiteHeader.astro` (+ `lib/nav-hints.ts`, CSS at the end of `apps/landing/src/styles/global.css`; the old underline `.motion-nav-link` removed from `motion.css`). Desktop: sections in one segmented track (current raised, a highlight slides under the pointer/focus; dark mode track = page colour so it still reads raised); groups open a panel with an icon + one-line description per known section (2 columns above 3 links, kept on screen). Phone: full-height sheet, 56px rows coming in one after another, page scroll locked, actions pinned at the foot. Still attached to the top edge (owner 2026-10-30), still hides on scroll; the floating pill trend was not adopted (holds ~4 links). English shows the full college name only from 1536px (overflowed at 1280). Checked: landing.spec 33/33 and a11y.spec, no overflow 768–1920 ar/en, light/warm/dark. docs/06 has the rule (after «الهيدر»).
- **Student «اليوم» (owner, 2026-12-15, «enhance the student dashboard»)** — branch `feat/student-today`, compared with boards StudentToday / DesktopStudentToday. Added: a summary under the title (date · «مستحق اليوم: N» · «متأخر: N» · «بث بعد N دقيقة»); course codes on the due rows; «نُشرت نتائج …» with the term GPA (latest term published in 30 days, `/me/results`) and the week's course/department/programme announcements (not college-wide) in «جديد في موادك». Fixed on real demo data: tasks 72 days late were counted «due today» and showed only a clock time — rows not due today now show their date, the next-step card adds the date when > 6 days off. Seen at 390/1280 light+dark through a separate Playwright browser with a local session for 26-IT-0001 (deleted after); results/announcements rows checked with mocked responses. Not done: term week number (no term start date in the API), teacher feedback on graded rows (not in the list API). Also merged: #358 soft depth (21fc565, deployed 23:39), #359 contact «email or phone» said once.
- **Soft depth (owner, 2026-12-15, «تنعيم الشكل والعمق»)** — branch `feat/soft-depth`. docs/06 first (§5 radii/shadows/card rule/theme reveal, §2.7 tiles, §6 tokens). Radii md 12 / lg 20 (were 10/16; sm 6). Shadows tinted per mode through `--shadow-ink` (navy / brown / black) in `tokens.css`; new `--shadow-soft`. Utility `card-soft` (surface + shadow-soft + rounded-lg + 1px border in `--card-edge`: transparent, `border-soft` in dark; CanvasText under forced colours). `Card` uses it; `Card framed` keeps the old bordered frame for cards holding a `<table>` (DataTable + 10 tables). 10 inline cards → `card-soft`. Inventory: Card 350 uses / 109 files, inline cards 10; inner frames inside cards left alone. Colour/border classes passed to Card still win (card-soft sorts first in the CSS); the dashed draft question card got `border-border`. Fields, buttons, button-links and menu rows moved `rounded-lg` → `rounded-md` (12px; 115 in 49 portal files + 21 on the site) so only cards and dialogs are 20px (owner took the recommendation); the segmented track is md+2px. Reveal falls back to the last press (pointerdown in the last second) when the button is unknown (Safari, Settings). Number tiles: utility `tile-tints` on a Kpi grid rotates success/danger/warning/info soft grounds with the family's strong ink (Kpi reads `--tile`/`--tile-ink`); `tone="danger"` now shows a «يحتاج متابعة» chip instead of a red figure. Grids: department Lectures, Admissions/Affairs/Department reports (department dashboard untouched, D20). `lib/tile-contrast.test.ts` (3rd contrast test). Theme reveal: `reveal()` in `lib/theme.ts` (View Transitions + clip-path circle from the pressed button, 450ms; instant under reduced motion or without the API; `html.theme-reveal` scopes the CSS in motion.css); ThemeToggle, ThemeRow and Settings pass their button. Boards not edited: deviations listed in `docs/prototype/README.md`.
- **Glass surfaces (owner, 2026-12-15: glass audit, then «execute»)** — branch `feat/glass-surfaces`. Audit (code only) found glass already on 7 sticky bars with mixed opacity (80/90/95%: at 95% the blur cost something and showed nothing) and the dialog dim copied 6 times. Done: tokens `--glass-mix` (87% light/warm, 90% dark) and `--scrim` (per mode) in `tokens.css`; utilities `glass-bar`, `glass-pop`, `scrim` in `theme.css` (opaque under `prefers-reduced-transparency`, without blur support, in print). Bars: phone title bar, bottom tabs, desktop top bar, `VisitorNav`, site header, programme CTA. `scrim` on FormDialog, Confirm, SemesterDialog, InstallPopup, Select sheet, «المزيد». `glass-pop` on the Select menu (≥ lg), PageEditor dock, ExamMonitor panel (phone). TakeExam header made opaque (its dims untouched). Lecture play button lighter glass. **Menus that drop from a glass bar stay opaque** (PageSearch, ThemeToggle, site header menus): inside the bar their blur sees only the bar (backdrop root) — seen in the browser. `lib/glass-contrast.test.ts` checks text and text-muted ≥ 4.5:1 on the thinnest glass over black/white/navy in all three modes (85% gave 4.45 over black → 87%). Rule in docs/06 §5. Merged #356 (12c7aaa), deployed 2026-12-15 20:12.
- **Admission card over the hero photo (owner, 2026-12-15 «execute»)** — branch `feat/hero-glass-card`. Home page ≥ lg, with a picture and an open cycle: the picture spans two grid rows and ends at the bottom; the card sits in row 2 (`lg:col-start-1 lg:col-span-2` — explicit, or auto-placement pushes it into new columns beside the picture) over the picture's lower edge as `glass-header` (85% navy, 20px blur; opaque under reduced transparency). Its own row, so a long owner headline can never run under it. Phone unchanged (solid card under the picture). `glass-contrast.test.ts` checks white and navy-200 on it over black/white/navy, all modes. Checked at 1280, 1024, 390 and dark, on the sample picture (local preview needed `SITE_SHOW_SAMPLE=1`, relaxed throttles, and the dev cycle opened for the check, then restored).
- **Production status report and the number as typed (owner, 2026-12-08: «نفذ اتصال على خادم الإنتاج واكتب تقريرًا عن حالته»)** — report in `Claude outputs/server-report-2026-12-08.md` (not in git): readiness «nothing BAD», 1,515 student records (all level 1, none with an account yet), backups and R2 fine, 32% disk, reboot pending for a kernel update (shared server: the owner's call), 9 demo accounts still there. Found: since 2026-12-07 01:23 every registration start from students' phones (16 from 5 phones) answered 400 `unknown_number` (body 280 bytes, measured); stored numbers are 8 Western digits, one began with U+2066 from the PDF. What they typed is not logged, so the cause is not proven: Arabic-keyboard digits, or students not in the lists (2023–2024, levels 1–3). Branch `fix/university-number-as-typed`: `core.text.clean_number` (Arabic/Persian/full-width digits → Western, no spaces or format characters) at registration, sign-in by number, import, the staff form, admissions' number and the transcript address; migration `students/0008` cleans stored numbers (a clash is left). Also seen: 34 `curl` calls to registration/start on the night of 12-07 (17 unknown number, 16 throttled; source unknown — Caddy keeps no access log) and PR #354 (deletion fixes) merged as f2bfb02. Open for the owner: reboot time, disabling the demo accounts, the `otp_ip` limit (20/hour per address) before students register from the college's network, whether the curl calls were his.
- **Deletion review (owner, 2026-12-07: «راجع دالة حذف الحسابات وحذف الأقسام، وحذف البرامج بها مشاكل»)** — branch `fix/deletion-flows`. The server functions were sound (dry run of every account, programme and department deletion on the dev data; 1,500 students ≈ 2 s preview / 4 s delete on both engines; 129 list routes crawled after deleting everything: none broken). Three faults, all fixed: (1) `FormDialog` let its submit climb the React tree: «حذف القسم وكل ما فيه» is shown from the department's editor (a form), so «احذف نهائيًا» also saved the editor (PATCH) and closed the dialog over a job still running — in production the admin saw «حُفظ», the department still listed, and a retry met the backups lock. Now `stopPropagation`, and the dialog stays until closed (`gone` state; report state has one button, `cancel={false}`). (2) «حذف البرنامج» on /system/structure answered 409 «مستخدم ولا يمكن حذفه» and stopped (delete-with-everything was only on the programme's page): for `records.delete_all` an `in_use` answer now opens `DeleteEverythingDialog` (kind `program`). The page's banner says «حُذف…» after a deletion, not «حُفظ». (3) `accounts.services.delete_account` left the account's request waiting for the department: the card stayed for good (approve and reject both 409) and a graduate's pending move kept the new record shut — `_close_requests_of` rejects them with «حُذف الحساب». Tests: `test_deleting_a_pending_account_closes_its_card_and_frees_the_record`, `FormDialog.test.tsx`, e2e `delete-with-everything` (department dialog to its end; programme from the structure page). **Production logs read (owner ran `ssh-add`, 2026-12-07; read-only):** the only deletion job ever run there (66 demo-file students, 2026-12-05, by the demo admin) succeeded with its backup; no backup failed. On 2026-12-06 the owner's own admin account (created 2026-12-05) tried «delete with everything» 11 times (2 departments, 9 on a student) and every one answered 400 `wrong_password` (body 209 bytes, measured against the three possible refusals), while he signed in with that account at will; on the two departments the editor's PATCH fired with it (fault 1), so he did not even see the message. Sign-in and `check_own_password` verify the same way, so the password sent was not that account's: the browser's saved login for the site was the demo admin's (used there before), or the keyboard was still Arabic after the name typed above. Fix: `components/OwnPassword.tsx` (`OwnPasswordField`, used by the deletion dialog and the three backup dialogs) names the signed-in account under the field and gives the password manager a hidden `autocomplete=username`; `PasswordField` says «لوحة المفاتيح عربية الآن…» when the hidden letters are Arabic (never refuses). Plain deletions on production worked (6 programmes, 3 accounts). The demo system admin (`@demo.ecst.test`) is still active on production next to the real one — the owner decides when to disable it. Known and left: `_accounts_of` is N+1 (≈ 3,000 queries for 1,500 students; seconds, inside the job).
- **Semester picker: every semester open, plain label (owner, 2026-12-07: «أنت فقط تجعله يختار الفصول الفردية… فقط أظهر المستوى والفصل الدراسي لا زيادة ولا نقصان، لا تخبره أن هذا فصله الأول في المستوى أبدًا»)** — branch `fix/semester-any-plain-label`. Supersedes two points of the entry below: (1) the pick is no longer limited to the current term's semesters — `semester_closed`, `open_semesters` and `term_order` are gone from the server, the API and the page; a student who picks a semester the term does not teach is placed and simply has no courses until a term teaches it (`follow_courses` unchanged); (2) the place reads «المستوى الثاني — الفصل 3» everywhere (`placeOf`: picker line, settings row, approvals chip) — never the semester's order inside the level.
- **The student picks their semester (owner, 2026-12-06: «الطالب يختار الفصل الدراسي من ١-١٠… اجعل الفصل إلزامي افتراضيًا ويمكن أن يتراجع عنه المدير»)** — branch `feat/student-picks-semester`. The college's lists carry no levels (the 1,515 real students import at level 1), so: two system settings — `registration_requires_semester` (default **on**) and `students_change_semester` (default off); `/register` opens on a prominent «خطوات إنشاء حسابك» screen, then asks the plan's semester with `SemesterPicker` (two semesters under each level, the ones not taught this term greyed, «أنت في المستوى … — الفصل …» at once); wide screens keep the steps in `AuthLayout`'s new `aside`. Server: `students/placement.py` (check / place / follow_courses / choose); `start` stores `RegistrationRequest.plan_semester`, applied when the account becomes the student's (complete, approval, graduate move) — a rejection changes nothing; the current term's courses follow (`Enrollment.source=auto`; bulk/auto enrolments of another level leave unless the student has work there; manual ones stay). An existing account whose semester nobody chose (`StudentRecord.semester_chosen_at` null) is asked once by `SemesterDialog` in `PortalShell` (no «later»; `POST /api/v1/me/semester`); with the second switch on, «تبديل الفصل» in the student's settings, once a term (`semester_changed_term`), audited, department notified. Staff-set placement (manual add, admissions conversion, level/semester edit) marks it chosen; the import leaves it null; demo and load-test students are marked placed. Not a matrix row (the student's own record, like email/phone) — note at the end of `docs/roles-matrix.md`; docs/03 §2 and §3.10, docs/05 §8.1, docs/07 updated. Tests: `accounts/tests/test_registration_semester.py` (12), `SemesterPicker.test.tsx`; the legacy registration tests turn the switch off in a fixture. Checked at 390, 768 and 1280 and in dark mode on the local demo (steps screen, picker, first-time dialog, change dialog). **After deploy:** every existing student account without a chosen semester gets the dialog at next sign-in — intended.
- **Registration names the wrong detail at once (owner, 2026-12-06: «الرسالة لا تصل… الطالب لن يستطيع اكتشاف خطأ في اسمه أو رقم النظام إلا بعد استلام رمز»)** — branch `fix/registration-immediate-feedback`. Cause: `start_registration` gave one answer for every case and mailed a code only on an exact match, so a student with a mistyped number, another programme, or a name spaced unlike the record («عبد الله» vs the lists' «عبدالله», «محمدعلي», «حمدناالله») waited on the code step for a mail never sent. Now: 400 `unknown_number` → `program_mismatch` → `name_mismatch` (each on its field), 409 as before for a record with an account, 400 `record_closed` for a record off the rolls or archived; no request and no mail unless matched. `core.text.names_match` ignores spaces. Page: errors under their fields (`ChoiceField` got `error`), code step has «إعادة إرسال الرمز» (after 60 s), «تعديل البريد» and a spam hint. docs/05 §8.1 and docs/07 updated. Checked at 390 and 1280 on the local demo. **Open:** (1) whether production mail itself is delivered was not checked (no SSH key loaded; logs unread) — after this, reaching the code step means a mail was sent; (2) `otp_ip` is 20/hour per IP across start/verify/complete (~6 students an hour from one network): raise before students register from the college network — owner not yet asked to decide.
- **Real students converted from the college's PDFs (owner, 2026-12-06)** — 47 exam-attendance PDFs (2023–2024, levels 1–3) → 1,515 students, no number twice. Files are local only, in `Claude outputs/students-import/` (not in git; real data, never publish): `excel/` (one file per PDF, programmes as first named) and `تعديلات جديده/` (owner's merges; `كل-الطلاب-ملف-واحد.xlsx` is the import file: رقم النظام | الاسم | البرنامج). The PDFs' fonts draw ligatures («با، نا، يا، تا، ثا، به، ته، نه، لمج») with glyphs that have no text mapping, so plain extraction drops letters from 160 names; they were restored from the glyph codes and checked against page images. Programme names follow production (owner merged the diplomas into «تكنولوجيا التنميه البشريه ( دبلومات)» HDT, incl. the former DABIT, and the three نظم programmes into «نظم معلومات متخصصه(إدارية - محاسبية - مصرفية)» B SIS); every row resolves with `students.importer.Programs` against production's public programme list. The owner uploads with his own account; first try gave 92 errors (DABIT no longer exists) — fixed in the file, re-upload not yet confirmed. No level column: every student imports at level 1 (owner asked twice whether to add the PDFs' level; no answer yet).
- **Launch film (owner 2026-12-03: «فيديو كعرض تقديمي يشرح كل مزايا النظام… يساعد في تدشين الموقع والتطبيق», «أضف آخر شيء جهة التنفيذ ستينج سيستمز… خصص له عرض جميل»; 2026-12-04 «نفذ توصياتك» after the sample)** — #347 merged (pipeline + student sample); #348 merged (the whole film and its vertical cut); branch `feat/launch-film-music` = `film/music.sh`. Decisions taken on my recommendations (the owner may change any): on-screen Arabic text and no voice, company name «ستينج سيستم» as on stingdev.pro, pace as in the sample. **Pipeline (`film/`):** (1) `film/shots/*.spec.ts` shoot stills into `Claude outputs/launch-film/shots/` (not in git): `student` (phone), `pages` (every staff page on the large screen 1280×800@2 → `name.png` and on the phone 390×844@3 → `name-m.png`; forms typed but never saved), `flows` (an application from the phone to the head registrar's acceptance and back; the offline strip; backups); the public site is shot **live from https://eust.edu.sd** (public pages, no sign-in; `FILM_SITE` overrides) because the demo copy marks its texts «مثال»; `common.collegeLogo` uploads `Claude outputs/launch-film/assets/college/logo-512.png` (the portal's public icon, fetched once from portal.eust.edu.sd/api/public/portal-icon/512.png; not in git) as the demo's logo before each spec, so every portal still carries the college's own logo. Run: `CI=1 E2E_PORTAL_DEV=1 pnpm exec playwright test -c film/playwright.config.ts` (~8 min, fresh demo data each run). (2) `film/film.js`: chapters `opening, visitor, applicant, student, teacher, administration, trust, closing, credit` (+ `creditShort` for clips) built with `chapter(at, card, role, parts)`; a part is `desk` (browser window) or `phone`; `?vertical` = 1080×1920 where a desk part shows the `-m` stills on the phone; timeline variables are registered non-inheriting (`@property` in film.css). QR codes in `film/assets/` were made with macOS CoreImage (no library) and read back. (3) `node film/render.mjs [--chapters a,b] [--vertical 1] [--frames 3,12.5] [--out file.mp4]`. **Outputs in `Claude outputs/launch-film/` (not in git):** `ecst-launch-film.mp4` (4:15, 1920×1080) and four vertical clips `clip-visitor-applicant.mp4`, `clip-student.mp4`, `clip-teacher.mp4`, `clip-administration.mp4`, all **with music** since 2026-12-04 (owner: «اضف موسيقي ولدها»); the silent renders are kept in `silent/`. **Music:** one generated instrumental bed, `music/bed-68s.mp3` (68 s, ElevenLabs Music v2.5 through the owner's Higgsfield connector; it took 9.89 of his 10 credits, about 0.11 are left, so another or a film-length track (≈37 credits) needs a top-up or a file of his own). `film/music.sh [track] [video.mp4 …]` lays a track under the silent renders: a track shorter than the video is repeated with a 5 s equal-power crossfade, the video ends on the track's own ending, level ≈ −18 LUFS. After any new render run it again (a render without sound found beside `silent/` is moved there first). I measured the levels (even across the joins, no silence) but cannot hear it: the owner judges the music by ear. Scenario page (written before production; the visitor chapter's words changed to match the live site): https://claude.ai/artifact/Tig1uBZirbHqwctyitTC8k. **Portfolio images (owner 2026-12-05: «جهز صور… في ملف أعمال https://stingdev.pro/ar»):** `film/portfolio.html` + `portfolio.js` (boards) + `portfolio.mjs` (renderer; `film/serve.mjs` is the file server it shares with render.mjs) make eight 16:10 boards from the film's stills (cover, student, teacher, admissions, administration, website, trust, themes) into `Claude outputs/portfolio/ecst/` (not in git): a 3200×2000 PNG and a 1600×1000 WebP each, plus `captions.md` (alt texts). The owner uploads them himself through his site's admin; on 2026-12-05 the project page's cover (`/media/library/webp/2026/09/7d3b…webp`) returned 404 and its «لقطات من النظام» gallery was empty. **Open:** the owner's remarks on the film and on the music; an English version (the words are all in film.js); the live site has no open admission cycle, no news and no WhatsApp number, so the film shows none of them; the demo data has no lecture video and no notifications.
- **GitHub Actions stopped by billing (2026-12-02 ~13:24 UTC)**: on main 2cf4d30 (#344 install popup) every CI job passed, but «End-to-end (Playwright)» (the summary job) was not started: «recent account payments have failed or your spending limit needs to be increased» (the repository is private since 2026-12-01, so Actions minutes are billed). Auto-deploy recorded 2cf4d30 `ci-failed` and will not retry that commit; the server runs #343. #344 was deployed by hand (`scripts/deploy-vps.sh portal`). **Resolved: the owner made the repository public again (2026-12-02)** — Actions free; #346 (e2e on main only) closed as not needed. Auto-deploy keeps its read-only token (harmless on a public repo). History scanned before: no IP, email, key or token. #344: the popup is skipped when `navigator.webdriver` (the e2e phone project is an iPhone, the sheet covered the sign-in button).
- **Owner 2026-12-02 «أضف التثبيت من الشاشة الرئيسية وشاشة تسجيل الدخول… بوب أب مباشرة… يظهر عند كل إعادة تحميل»** — branch `feat/install-popup`. `components/InstallPopup.tsx` on /login and on «/» (every signed-in role, PortalShell): bottom sheet on phones, dialog ≥ lg; «تثبيت» (browser offer from lib/install.ts) / «ليس الآن»; on iPhone Safari's steps + «حسنًا». Shown only when the browser offers the install or on iOS, never in the installed app; «ليس الآن» lasts for the page load (module variable), so it asks again after every reload but not again on the home screen right after signing in. Verified at 375 and 1280, light and dark.
- **Owner 2026-12-02 «لا أستطيع تثبيت الويب المتقدم»** — branch `fix/install-prompt`. Production checked: manifest, icons (192/512 RGBA, maskable/apple RGB), service worker active; headless Chromium `Page.getInstallabilityErrors` = none. Cause: `beforeinstallprompt` fires once on load, but /install (lazy, after sign-in, from the settings) listened only while mounted, so its «تثبيت التطبيق» button never showed. `lib/install.ts` keeps the offer from startup (`listenForInstallOffer()` in main.tsx), `useInstallOffer`/`install()`; the page adds a hint (open in Chrome itself, not inside WhatsApp/Facebook; ⋮ → install). iPhone: Safari → Share → Add to Home Screen (no prompt exists).
- **Owner 2026-12-02: registration said «الحساب مستخدم» at the password step; accounts with activity could not be deleted («يجب أن يكون الحذف متاحًا حتى لو كان مرتبطًا بأي نشاط، يبقى النشاط محفوظًا»)** — branch `fix/delete-any-account`. Cause: a student whose record was deleted kept his account (deletion refused for any account that acted), so its email blocked registering again. (1) Every FK to User that was PROTECT is now SET_NULL (13 migrations; `OfferingInstructor.user` CASCADE); serializers show `core.text.DELETED_ACCOUNT` («حساب محذوف») for a missing author; `notify` skips None. `delete_account` deletes any account (still not oneself, still `_not_above`). (2) `complete_registration` takes back a left-behind student account (`_left_behind`: no record, roles ⊆ student, not staff, no upheld identity report) — new password, record's name, roles again on approval, sessions revoked. Incorporated the earlier uncommitted IntegrityError change (`_new_student_account`). docs/03 «حذف حساب» rewritten; roles-matrix unchanged (same permission).
- **App logo and warm default (owner, 2026-12-02: «أصلح تصميم اللوقو في تطبيق الويب المتقدم… واجعل الوضع الدافئ الافتراضي في شاشة تسجيل الدخول»)** — branch `fix/app-logo-and-warm-default`. The logo (a JPEG: round emblem on a white rectangle, a faint «مستقل» watermark under it) showed as a white box on warm/dark. `content/portal_icons.cut_out` keeps the drawing's box (ink = a channel < 220), cuts a round emblem to its ellipse (no ink in the box's corners) or anything else to a rounded rectangle, and only trims a logo with its own transparency; used for mark/192/512/maskable/apple (not the badge: its ink test needs the paper); cache key `portal-icon:v2`. Sign-in logo 56 → 64 px. Theme: `lib/theme.ts defaultTheme()` = warm in the installed app (display-mode standalone / navigator.standalone), system in a browser tab; «system» is now stored when chosen; same rule in index.html's first-paint script; manifest background_color = warm bg.
- **Student import by programme name (owner, 2026-12-02)** — merged #339: required columns = university number, name, programme (name ar/en or code; a shared name asks for the code); level optional (new = 1); English headers University Number / Student Name / Program. Template and a 66-row demo file (numbers 999PPSSS, digits only per owner) in `Claude outputs/` (not in git). Owner: university numbers are digits only — not enforced in code yet (check production for letters first).
- **Private-repo auto-deploy confirmed (2026-12-02)**: the server deployed 32431a8 (#336) on its own with the token; readiness all ok except the auto-deploy failures from before the token. `fix/readiness-since-deploy` (#337): readiness.sh counts auto-deploy failures only since the last successful deploy (or the last day, whichever is later).
- **Sender address, owner 2026-12-01**: eust.edu.sd is authenticated and branded in Brevo (brevo-code, DKIM brevo1/brevo2, DMARC with Brevo rua); `scripts/vps/set-sender.sh` set `DEFAULT_FROM_EMAIL="no-reply <no-reply@eust.edu.sd>"` (owner: sending only, no mailbox; earlier «info <support1@…>» hard-bounced its own test — no mailbox at Hostinger) (same Brevo SMTP), restarted; the test (`set-sender.sh` 2nd argument, sent to `$OPS_ALERT_EMAIL`) arrived (owner: «done», 2026-12-01). GitHub token installed by the owner (set-github-access.sh): auto-deploy reads the private repository again.
- **The repository became private (owner, 2026-12-01 ~22:27)**: auto-deploy failed every 2 min («could not read Username for github.com»; ops alert mail). Owner chose «keep private + read-only token». Branch `fix/autodeploy-private-repo`: autodeploy.sh reads CI from the Actions API (runs by head_sha → jobs, same required names) with `GITHUB_TOKEN` from autodeploy.env in a header from Python's environment (never argv/sudo log); `scripts/vps/set-github-access.sh` (scp with autodeploy.sh, `ssh -t … sudo bash /tmp/set-github-access.sh`) asks the fine-grained token (only this repo; Contents + Actions read-only), validates it, writes autodeploy.env and /opt/ecst/.git-credentials (ecst, 600, credential.helper store), installs the new autodeploy, test-fetches. Renew the token before it expires (same script).
- **Owner 2026-12-01: «eust.edu.sd يصبح هو الأساسي»** (DNS at Hostinger, owner's account). DNS checked: A @, www (CNAME @), portal → the server; MX/SPF/DMARC = Hostinger mail (kept); the AAAA @ to Hostinger was deleted by the owner (it would have sent IPv6 visitors and Let's Encrypt there). Branch `feat/move-to-eust-domain`: `scripts/vps/set-domain.sh` (plan by default, `--apply` to switch: Caddy rewritten and validated first, then /opt/ecst/env — old hosts kept in ALLOWED_HOSTS/CSRF/PUBLIC_SITE_ORIGINS, DEFAULT_FROM_EMAIL untouched — autodeploy.env VITE_SITE_URL, build-site SITE_URL and SITE_NOINDEX removed; reload Caddy; restart; wait for the new cert; site rebuild; portal rebuilt with `AUTODEPLOY_FORCE=1` (new option in autodeploy.sh); checks incl. 301s from the old addresses). Email from @eust.edu.sd: later (Brevo DNS records).
- **Owner 2026-11-30 «تأكد من محتوى الصفحة الأمامية يتم تغيير قيمها من لوحة التحكم، جميع المحتوى، بما فيها الرسوم ودليل ولي الأمر»** — branch `feat/site-content-editable`. Audit: fees = each programme's `annual_fee_sdg/usd` (admin «الهيكل») + the official page `admissions/fees` (not yet published on production); trust figures, licence, hours, contact, hero image, logo — all editable. Gaps fixed: SiteSettings `hero_title_ar/en` (migration content/0015; home headline, one line per line, blank = built-in); `seo.description` and `social` (7 networks, https only, validated) now in «إعدادات الموقع», social links shown in the site footer; `name_en` editable; official pages `parents` (its text replaces the built-in answers; fees/licence/programmes still from data) and `admissions/faq` (headings = questions → the admissions page's FAQ) — created as drafts, shown once published; excluded from `[...path]`; page descriptions take the college name from the settings (`{college}` in lib/descriptions.ts, filled by Base). Left as product text (not college content): UI labels, empty states, the four apply steps, the app promo. e2e `site-settings-content.spec.ts`; landing «parents» test expects the published guide.
- **Readiness, owner 2026-11-30 «تأكد من جاهزية النظام للعمل» / «هل هنالك ما يجب تصحيحه»** — branch `fix/site-links-and-readiness`. Outside checks: health, site (108 pages crawled, no broken link), portal, public API, TLS (to 2026-12-30, auto), /admin and the schema closed; `pnpm audit --prod` clean. Fixed: the site's `href()` (apps/landing/src/lib/i18n.ts) encodes each path part once — a department code with spaces («GRAD - MBA», production data) gave links with raw spaces. New `scripts/vps/readiness.sh` (read-only; `ssh … 'sudo bash -s' < scripts/vps/readiness.sh`; ok/BAD per line, READY at the end) — waiting for the owner's run. **Uncommitted changes not mine** in `backend/accounts/services.py` + `accounts/tests/test_registration.py` (registration: an IntegrityError that is not an email race is re-raised) — asked the owner whose they are; left untouched.
- **Database and relations review, owner 2026-11-22 «افحص قاعدة البيانات والعلاقات وقارنها»** — branch `chore/data-model-check`. Compared every model (17 apps, ~95 models) with docs/05 §6: the code was right and the document behind (RoleAssignment.role is a string, no college FK; ActivationToken→user; Exam opens_at/closes_at, no total_marks; MisconductReport→offering; LiveSession cohort = program+level; DeletionRequest record kinds; degrees; files/core apps missing) — docs/05 §6 rewritten to match. Data checks: dev SQLite clean (6 shared legacy courses are expected), migrations applied on both. New read-only `manage.py check_data` (`core/integrity.py`, 14 cross-table rules, exit 1 when broken; runbook §14) — the owner can run it on production. Not done: a DB-level case-insensitive unique email (the code lowercases everywhere; run check_data on production first).
- **Second review of the Bunny work (#329, #330), owner «توصياتك» 2026-11-18** — branch `fix/bunny-review-2`. (1) A video whose send was lost with a restarted worker: `files.services.resume_stuck_videos` (beat every 15 min) queues `processing` local videos older than an hour whose file is still on the disk; `send_video_to_bunny` holds `video-send:<pk>` in the cache (3 h) so two sends never overlap. (2) Portal player: renewals count only failures in a row (reset on `playing`); three in a row → the retry screen. (3) `BunnyStorage.delete` refuses «», «/» and folder names (a DELETE on a folder empties it); `trash.discard` drops them. (4) `trash.purge_unfinished_uploads` (24 h) cleans `FILE_UPLOAD_TEMP_DIR`; purge runs every 6 h, 500 at a time. Left: Stream deletion not deferred (Stream unused), `MEDIA_BACKEND` checks in several places, end-to-end deletion tests on Bunny.
- **Review of the Bunny PRs (#327, #328), owner «توصياتك» 2026-11-16** — branch `fix/bunny-review`. (1) `BunnyStorage.get_available_name` adds a random part to every new name (videos and site images kept the uploader's name; a PUT replaced a file of the same name). (2) On Bunny the backups hold no files, so `files/trash.py` defers deletion: `discard()` records `DiscardedFile` (migration files/0004) due in `FILES_KEEP_DELETED_DAYS` (30 = R2 copies kept); the daily beat `files.tasks.purge_discarded_files` removes them; locally it deletes at once. Used by core/deletions, learning lecture/assignment files, content media, admissions replaced documents. A restore brings back the list as it was. (3) A video uploaded on Bunny is staged on the server disk (`files.services.staging_disk`, status processing) and sent by `files.tasks.send_video_to_bunny` (5 retries, then failed). Server checked 2026-11-17: Caddy (no body limit), gunicorn gthread timeout 60 (long requests fine), but `/tmp` is tmpfs 3.8 GB with PrivateTmp — so `fix/uploads-temp-on-disk` sets prod `FILE_UPLOAD_TEMP_DIR` = `MEDIA_ROOT/.uploading` (made at startup). (4) `_request` timeout 60 s except PUT (600). (5) `set-bunny-storage.sh` only replaces the keys it writes. (6) A restore unpacks a copy's files in `MEDIA_ROOT/.restore-files-*`; `core.backups.is_upload` is the one rule for the archive and the move. (7) Portal `LecturePlayer`: on a video error it fetches a new signed link and resumes (10-minute links, long lectures). Skipped: site CSP `img-src https:` (narrowing needs a build variable on the server), `_ServerDisk` simplification.
- **Owner 2026-11-16 «الفيديوهات تبقى على bunny storage»** — branch `feat/videos-on-bunny-storage`: Bunny Stream is optional (`files.services._stream()` = bunny and `BUNNY_STREAM_LIBRARY_ID`); without a library a video uploads through the platform into the private zone (provider `local`) and plays from a signed CDN link. `set-bunny-storage.sh` asks 7 things only (no Stream, no webhook), re-asks a wrong answer, adds https:// itself. The owner's first runs (2026-11-16) stopped before writing anything (an address without https://, an address in the zone-name field); the platform stayed local.
- **Owner 2026-11-16 «ننقل التخزين إلى bunny، كل الملفات كتخزين دائم»** — branch `feat/files-on-bunny`. Code only; the switch on the server is the owner's (needs his Bunny account): runbook §13. Two storage zones: private (`BUNNY_STORAGE_*`, token-signed pull zone) and public (`BUNNY_PUBLIC_STORAGE_ZONE/KEY`, `BUNNY_PUBLIC_URL`); `files.bunny.BunnyStorage(zone, key, base_url)` streams uploads, lists (`inventory`, `size`). prod settings read the keys even with `MEDIA_BACKEND=local` (the move runs before the switch). `files/move.py` + `manage.py move_files_to_bunny [--dry-run]` (same names, skips `private/backups` and `.replaced-*`, idempotent by size, verifies) and `check_bunny_storage` (probe write/read/delete, unsigned link must fail). Backups stay on the server disk always: `core.backups.default_storage` is a proxy (`_ServerDisk`) used by backups/restore/offsite/organization.backups; a restore of a copy with files on Bunny pushes them (`files.move.push_archive`) before the DB changes. A deleted `VideoAsset` on Stream is deleted there (`files/signals.py`). CSP: portal `connect-src https://video.bunnycdn.com` (TUS), site `img-src https:`. `scripts/vps/set-bunny-storage.sh` does keys → check → move → switch → move again → site rebuild → shows the Stream webhook URL once. Local files are kept; deleting them is the owner's call after a week.
- **Owner 2026-11-16 «حذف قسم/برنامج/مادة/محاضرة يحذف كل ما به» («توصياتك، نفذ»)** — branch `feat/delete-program-and-lecture-contents`. Programme: new kind `program` in `core/deletions.py` (`PROGRAM_ROWS` = department's minus the department; students, their accounts, courses with `program`, then the programme; `end_program_links` logged first), always a job + backup (`_in_background`), confirm = its Arabic name; `programs.delete` (SA, DH `dept`; not PH, not SS) lets the department's head ask (`DeletionRequest.Kind.PROGRAM`, migration content/0014), the admin approves through `/api/v1/deletions`. Deleting a course/programme/department now calls `request_site_rebuild` on commit. Lecture: `learning.services.delete_lecture` takes the linked assignments (submissions, grades, uploaded files; audit keeps submitters and grades) and the lecture's own files/videos (not those another lecture uses; one still protected elsewhere stays); `LectureSerializer.can` (retrieve only, deleters only) gives the counts; delete button on the lecture page; the department list's confirm fetches the counts. Portal: programme page «حذف البرنامج وكل ما فيه» (admin) / «طلب حذف البرنامج» (DH). Removing a video from Bunny Stream when its row goes: done in `feat/files-on-bunny` (`files/signals.py`). Tests: `core/tests/test_delete_program.py`, `learning/tests/test_lecture_deletion.py`, `e2e/tests/delete-program-and-lecture.spec.ts`.
- **Owner request 2026-11-16 (screenshot of /department/courses): layout, semester filter, deleting coursework** — merged #325 (and #310 course validation, 2026-11-16). (1) The courses' filter bar is two rows (search + selects; chips + «مادة جديدة»). (2) The semester select lists every semester of the programme's plan (`planSemesters`, value = plan semester n; with a level chosen only that level's two). (3) Deleting an assignment that has submissions: `DELETE /api/v1/assignments/{id}?with_submissions=1` (409 `has_submissions` without it), audit `assignment.delete` keeps who submitted and their grades. (4) Deleting one submission: `DELETE /api/v1/submissions/{id}` for `OfferingAccess.delete_submissions` (learning.delete holders + the offering's teacher; not the TA nor the student), audit `submission.delete`; the student may submit again. `AssignmentSerializer.can` only on retrieve. Matrix section «قرارات المالك 2026-11-16». Tests: `learning/tests/test_coursework_deletion.py`, `e2e/tests/coursework-deletion.spec.ts` (the confirm is `role=alertdialog`).
- **Off-server backups on Cloudflare R2 (owner gave the bucket `ecst-backup`, 2026-11-16):** `core/offsite.py` syncs every kept backup (encrypted as is) to the bucket and keeps the newest `OFFSITE_BACKUP_KEEP` (30) of all copies — never uploading one it would prune; `core.tasks.sync_offsite_backups` after each backup (`backups._copy_off_the_server`) and every 6 h (beat), alerting ops on failure; in `ALWAYS_RUN`; status on «النسخ الاحتياطية» (`offsite`). boto3 in the `prod` extra. Keys only in /opt/ecst/env via `scripts/vps/set-offsite-backup.sh` (asks on the terminal); the owner runs it after the deploy, with the account id from the dashboard address (not in the repo). Recovery in docs/runbook.md.
- **Owner requests 2026-11-15 — approved plan in progress** (`docs/plans/2026-11-15-owner-requests.md`): #319 degrees (higher diploma, PhD), #320 programme→level→semester filters, #321 audit option «ب» — merged. **Delete with everything** (PR `feat/delete-with-everything`): `core/deletions.py` (per-kind allow-list `OWNED`, preview = rolled-back deletion, audit copy incl. the student's record, files removed on commit, student-only accounts go with their record), `core/deletion_views.py` (`/api/v1/deletions/preview`, `/deletions`, `/deletions/jobs/<id>`; department or > 50 students → `core.tasks.delete_records` after a backup under the backups' lock), `records.delete_all` (system admin only; in DELETING), AuditLog actor/department/program are now `DO_NOTHING, db_constraint=False` (migration audit/0003) and `accounts.services.delete_account` still refuses an account that acted. Portal: `components/DeleteEverything.tsx` (rendered in a portal — a form inside the department editor's form submitted the outer one), bulk selection on «سجل الطلاب», buttons on the student page, courses and structure. **Next: the heads' deletion requests** (`deletions.request` for DM/PM, approval by the system admin only, executing through `core.deletions.delete(..., request_id=)`).
- **Owner requests 2026-11-15 — plan done** (`docs/plans/2026-11-15-owner-requests.md`): #319 degrees (higher diploma, PhD), #320 programme→level→semester filters, #321 audit option «ب», #322 delete with everything (system admin: `core/deletions.py`, `core/deletion_views.py`, job + backup for a department or > 50 students, `records.delete_all`, audit references without constraint — migration audit/0003), and the heads' requests (`DeletionRequest` kinds `student`/`course` with `targets`/`preview`, `/api/v1/deletion-requests/records` and `/mine`, `deletions.approve_records` = system admin only, approval = `/api/v1/deletions` with `request`, the request approved in the deletion's transaction or at the end of the job). Portal: «طلب حذف» on the department's students and courses, «طلبات الحذف التي أرسلتها» (/deletion-requests), the admin's «طلبات الحذف» approves through `DeleteEverythingDialog`. Results display needs no code (owner turns off «الدرجة الكلية» and «النقاط»). Waiting on the owner: `OPS_ALERT_EMAIL` (later).
- **CSP and first paint (R56, R92), 2026-11-15 — owner: «توصياتك».** Site: Astro `security.csp` (hashes per page; img/connect/form to the API origin; style attributes allowed). Portal: `ecst-csp` Vite plugin (build only) with the inline theme script's hash; frames only youtube-nocookie and Bunny. E2E now runs the **built** portal (`E2E_PORTAL_DEV=1` for the dev server): 244 passed under CSP. Sign-in shell draws 600 as 700 and 500 as 400 (two weights, 123 KB); portal logo is `portal-icon/mark.webp` (128 px), print keeps the original (`useSiteLogo({ full: true })`).
- **Owner requests 2026-11-15 — plan written, NOT approved yet:** `docs/plans/2026-11-15-owner-requests.md` (degrees higher diploma + PhD; course/lecture filters programme→level→semester; audit option «ب»; deletion requests by DH/PH approved by the system admin only; delete-with-everything + bulk for the admin, backup before a department or > 50 students). Results display needs no code: the owner turns off «الدرجة الكلية» and «النقاط» in /results/settings. Off-server backup waits for the owner's Cloudflare link; `OPS_ALERT_EMAIL` later.
- **Review 2026-11-15 fixed — six PRs (owner: «أوافق», decisions 1 and 2 as recommended).**
  #309 restore safety (R115–R121, R125: one owned backup lock `core.backups.holding`, session
  epoch `SystemSettings.session_epoch`/claim `ep` — everyone signs in again after a restore,
  put-back or stay-closed `manage.py maintenance --open`, write drain, `PlatformTask` skips
  worker tasks during maintenance, `release.sh` waits via `maintenance --wait-idle`); #310 course
  level/legacy move (R93, R94); #311 concurrency (R95–R98: submission/membership/notification
  locks, outbox claim-then-send); #312 programme logic (R99–R102, R104, R108, R109; **R107 left
  as built** — the demo and landing E2E rely on the department manager appearing as «رئيس
  القسم»); #313 migrations (R103, R106 + `core/tests/test_migrations_down_and_up.py`);
  `fix/review-small` (R105 exam reopen says unsent answers, R110 Astro 7.4.12 — **reverted in #315**: every patched Astro needs Node ≥ 22.23.4 and the server's /opt/ecst/node is 22.23.3, so the site build failed after the deploy; CI now uses `.node-version` (the server's Node). The owner upgraded the server's Node to 22.23.5 (`scripts/vps/upgrade-node.sh`, old one kept in /opt/ecst/node-v22.23.3) and installed `install-site-build-coalesce.sh` (a rebuild asked mid-build is built after it, #316); #317 brings Astro 7.4.12 back with `.node-version` 22.23.5. R112 crawl skips
  test-made departments, R114 docs, R122 daily purge of uploads, R123 no links in archives,
  R124 scrypt cap 2^18). Status table in the report §4.1.
  **Next:** R111 (`/link-test`, owner's phone results, then delete the page); open from
  before: R56 CSP, R92, `OPS_ALERT_EMAIL`, an off-server backup.
- **Review 2026-11-15 done — report and solution plan:** `docs/qa/comprehensive-review-2026-11-15.md`
  (scope `7848dd0`→`1ddc672`, #283–#307), evidence and probes in `docs/qa/evidence/review-2026-11-15/`.
  33 findings R93–R125: 🔴 R115 (an old JWT opens another account after a restore — user ids
  reused, no epoch), R116 (the daily timer prunes the copy being restored), R93 (course level
  check is dead code). (Restore buttons: safe since #309 is deployed.)
  The plan is six PRs in order: restore-safety, course-validation, concurrency-writes,
  programme-logic, migrations-reversible, review-small. Owner decisions in §4 (R99 roster, R102
  legacy shared courses, R111 link-test). The QA inventory tool learnt the programme roles.
- **Scope review, 2026-11-15** (owner: «تأكد أن رئيس القسم ومشرفه يتحكمان على مستوى قسمهما فقط،
  ومنسق البرنامج ومشرفه في برنامجهما فقط»): probed every endpoint as the head/supervisor of
  another department, of a sibling programme and of a programme elsewhere — every read of
  `READS` (with each scope filter in the query string), every write route with validation
  switched off, the routes the generic pass cannot address, 22 creates into the programme, and
  again with a teacher + TA role added. **No leak on SQLite or PostgreSQL.** Kept as a guard:
  `tests/permissions/test_scope_isolation.py` (proven to fail when the scope is widened
  either in `Scope.allows` or in `Scope.q`). Note: several actions validate the body before
  looking the object up, so an out-of-scope caller gets 400 before 404 — not a leak, the test
  switches validation off to see the scope alone; `users/{id}/set-active` is decided in the
  service by `ACTIVATABLE_ACCOUNTS`, tried with a real body.

- **Backups: download and restore from the portal** (owner, 2026-11-14: «لا أرى من أين أحمّل النسخة،
  ولا زر للاستعادة… قد ننقل النظام لاستضافة أخرى… أريد أزرارًا»; he approved my three
  recommendations with «نفذ»): (1) the downloaded file is encrypted with a password typed at
  download, not the server key; (2) download and restore are the **system admin's alone**
  (`backups.download`, `backups.restore` in `rbac.ADMIN_ONLY` — the supervisor is not added;
  two new matrix rows); (3) restoring an **uploaded** file only on an empty platform (no
  students). Three phases, one PR each — **all merged (#303, #304, #305) and deployed
  2026-11-14** (checked on public pages only: `/api/public/maintenance` answers, the three
  endpoints answer 401 to an anonymous caller, health ok; portal bundle `index-DpFUA77y.js`).
  **Not tried on production by me** (no sign-in there): the owner's first download and, if he
  wants, a restore on the demo are his to press. **Still open for the owner:** an automatic
  copy off the server (the button depends on someone remembering); a real move drill on the
  new host before any DNS switch (runbook §5).
  1. **Download — `feat/backup-download`.** `core/backups.py`: `package()`/`read_package()`
     (format `ECSTPKG1`: scrypt salt + sealed records I/D/F/E), `iter_plain`, an
     `ecst-info-<stamp>.json.enc` note of counts beside each copy, SQLite copies in dev
     (`dump_to`). `organization/backups.py` (views moved out of `organization/views.py`):
     `GET /backups` gains `copies` and `now`; `POST /backups/download` (own password again →
     one-time link, audited `backup.download`, all admins notified) and
     `GET /backups/file/<ticket>` (streamed). Portal: `components/FormDialog.tsx`, rows per copy
     with «تنزيل». E2E `backups.spec.ts`; **E2E now has its own media folder**
     (`backend/media-e2e`, emptied by `serve-api.sh`) and dev has a backup key.
  2. **Restore a kept copy — `feat/backup-restore`.** `core/restore.py` (`run`: check →
     maintenance → a copy of the present → database all or nothing → files swapped into
     `media/.replaced-<time>` → migrate; state in the cache key `restore-state`),
     `core/maintenance.py` + `MaintenanceMiddleware` (503 `maintenance` on `/api`; health and
     `GET /api/public/maintenance` stay open; the switch expires 3 min after its keeper stops),
     task `core.tasks.restore_backup`, `POST /backups/restore` (own password; queued with
     `transaction.on_commit`). PostgreSQL: `pg_restore` to SQL, then
     `psql --single-transaction` after dropping every table of the schema. Portal:
     `MaintenanceGate` (signal `MAINTENANCE_EVENT` from `@ecst/api`), «استعادة» with the
     numbers now/in the copy, the word «استعادة» and the password. Proven on real PostgreSQL
     (`test_a_real_restore_on_postgresql`) and in E2E on SQLite.
  3. **Restore an uploaded file on an empty platform — `feat/backup-restore-upload`.**
     `backups.platform_is_empty()` (no StudentRecord), `package_unlock()` (the key the file's
     password makes; the worker gets the key from the cache, never the password),
     `restore.run(..., upload=, key=)` (refused `not_empty` otherwise; the uploaded file is
     removed whatever happens). Endpoints: `POST /backups/uploads` → `PUT
     /backups/uploads/<id>?offset=` (raw chunk, appended only where the file ends; 409 says
     how much arrived) → `POST /backups/uploads/<id>/restore`. Portal:
     `lib/backupUpload.ts` (4 MB chunks, five tries with a growing pause, resumes from the
     server's count), «استعادة من ملف» shown only when `GET /backups` says `empty`. The move
     itself is a test on real PostgreSQL (`test_a_real_move_to_another_host_on_postgresql`);
     the runbook §5 has the owner's steps and what the file does not carry (VAPID, field key,
     mail settings). **Lesson from CI (#304):** the runner's PostgreSQL tools are newer than
     the service (17 vs 16) — `restore.fit_script` drops settings the server lacks.

- **Next review** (owner, 2026-11-10: «اكتب خطة مراجعة بعد قراءة الوثائق»): work order
  `docs/qa/comprehensive-review-plan-2026-11-10.md` — scope #234–#264 since report `c8479a8`;
  the owner added a full-round scope section (coverage registers, journeys, sizes) and sent it
  back to run. **Round 1 done** — report `docs/qa/comprehensive-review-2026-11-10.md`:
  step 0 K1–K8 (#266; «staff» = holds a role other than student), baseline (all green; local
  local E2E: the installed Google Chrome closes mid-test; run with `CI=1 pnpm e2e …` (Playwright's own Chromium) and it is reliable),
  inventory registers (`bash scripts/qa/inventory.sh <dir>` → site/portal/backend/fit CSVs),
  axis 1.1 known hypotheses proven by probes and fixed (#267: R57–R60, R62, R63; statuses
  `move_pending`, `stale`; `StudentRecord.account_moved_at`). **Open for the owner:** K1's
  definition, R61 (new student in a stopped programme), R65 (download manager D25 not built),
  docs differences. **Round 2 done** (#269): axes 1.3 and 1.2 — R67–R72 proven and fixed (merge:
  member of both departments, inquiries and news follow, no merge into a stopped department,
  roles end; promotion: no run for nobody, the college after departments moves the rest; levels
  not lowered under students). **Round 3 done** (#270): axis 2 — the 19 writes added since the
  roles audit × 15 roles match the matrix (`tests/permissions/test_new_surface_writes.py`); R73:
  `/me` → `deletes` + `canDelete()` hide deletes the server refuses (structure, redirects, media,
  result batch). **The owner's decisions («نفذ توصياتك», 2026-11-10; `feat/review-decisions`):**
  five rows added to roles-matrix (`users.create`, `roles.grant` — new capabilities derived
  from `CREATABLE_ACCOUNTS`/`GRANTS` —, `deletions.approve`, `site.news`,
  `staff_profiles.moderate`); «staff» = holds a role other than student, the name still from the
  student record; a stopped programme takes a hand-added student and the form warns (R61); the
  download manager D25 is written as deferred (02, 07, 09); the docs differences are fixed (03
  v2.5, 05 §6/§8.7/§12, 07 v1.1 with §2.18 «actual routes» generated from the inventory,
  ui-profile, runbook §1). Not decided: an «undo the last promotion» button. **Round 4**
  (`fix/admissions-identity-review`): admission intakes R74–R77 (an intake with applications
  keeps its programme and cycle; its window is checked; a stopped programme is not opened),
  identity R78–R80 (import upper-cases the number; registration matches it in any case; one
  notification per account's first report), axis 3 (the migrations go down and up on both
  engines; no new write without an audit entry). **Round 5** (`fix/review-round5`): R81 (a hidden
  notification's queued push and pending emails are stopped: `Outbox.notification`, status
  `cancelled`), R82 (a staff photo is in use in the media library); axes 1.4–1.7, 4, 5 sound
  (Select keyboard test, six constant query counts). **Next:** axis 8, bundle size/Lighthouse;
  fill `fit.csv`. Never run probes or other work while E2E runs. Axis 6 read-only done (owner ran `scripts/qa/vps-readonly.sh`; all healthy; R83: backup files
  are world-readable — fixed #275, owner ran chmod 600). **Rehearsal on a restored production copy**
  (owner's approval; `scripts/qa/vps-export-backup.sh`; local copy deleted after): the 11 merges all
  succeed (20 → 9 departments); the 2 pending migrations take 2 s; R84 — `purge_demo` deleted the
  college's logo/share/hero (uploaded with a demo account): fixed, pictures in use stay unless
  samples. **Gotcha:** dev settings ignore `DATABASE_URL` (always `backend/db.sqlite3`); for any
  other database use `DJANGO_SETTINGS_MODULE=config.settings.test` and print the engine first.
  Axis 8 (PR «qa/review-axis8-a11y»): R85–R87 English reaching pages (exam builder, applicant
  form, import) fixed with gettext + Arabic; permanent guards `core/tests/test_messages_in_arabic.py`
  (AST scan for un-gettext'd English sentences + no untranslated/fuzzy .po entries). R88 in-page
  search uses `matches()` (`apps/portal/src/lib/search.ts`). axe now covers 7 new pages + the
  /register report form; larger text for every role. Bundle 148.5 kB JS first load (budget 200).
  #277 merged. fit.csv filled (inventory/fit_run.spec.ts + fit_fill.py, run with CI=1): 276 ok,
  30 unreachable by link, 0 fail after R89 (application print email overflow, fixed).
  #278 merged. Journeys (§3) as permanent E2E: journey-admission / journey-coursework /
  journey-site-event; the dev site now re-reads the API per request (astro dev cache hid new
  content). Left: results→student and deletion-request journeys in the browser; Lighthouse.
  #279 merged (journeys + R91 audit column). Then R90 (university number case in results
  import, transcript address, admission staff number) + journey-results.spec.ts.
  #280 merged (R90). Then journey-deletion.spec.ts and perf (docs/qa/evidence/review-2026-11-10/perf:
  site LCP ok, portal login 2.7–2.9 s > 2.5 → R92 on the owner's list: 3 font weights, raw logo).
  #281 merged. **Review 2026-11-10 closed** (report §6): all 26 probes fail on 7848dd0
  (verify-7848dd0.txt); only R92 open (owner: font weights, resized logo). Findings continue from R93.
- **After the review (2026-11-11/12):** #283 — from the installed app, links to the college site
  leave for the phone's browser (`siteLink()` in `apps/portal/src/lib/site.ts`: iOS 17+
  `x-safari-https://…`, an installed iPad without a version judged by `Object.groupBy`; Android
  `intent://…#Intent;…;S.browser_fallback_url=…;end`; computer `target=_blank`). Not yet tried on a
  real phone: ask the owner which phone if it still stays in the app. #284 — the warm mode is a
  warm paper (cream + dark brown ink, brand blue/red), owner: «الوضع الدافئ سيئ»; first version
  was a muddy dark grey-brown. #285 — CI E2E survives apt outages (Chromium must still start).
  #286 — code-review fixes of #283–#285 (one `isStandalone()` in `lib/push.ts`, E2E checks every
  site link on /login and /track).
- **The department is only a container (owner, 2026-11-13)** — «الأساس هو تنسيق البرامج، لكل
  برنامج رئيس»: courses, lectures and students live in a programme; a department head is
  optional and, where appointed, runs every programme of the department.
  - #296 a course belongs to one programme (`Course.program` required for new ones, department
    derived, code unique in the programme); staff are linked to programmes, many to many, any
    department (`DepartmentMembership.program`). Migration `academic/0006` guesses nothing:
    legacy rows with no programme keep working (a shared course, a department-wide member).
  - #297 roles `program_manager` / `program_supervisor` (`RoleAssignment.program`),
    `Scope.programs`: `allows(department, programme)`, `filter/q(dept_path, programme_path)` —
    an endpoint that names no programme path shows a programme role nothing. Matrix columns
    PH/PS with `prog`; `tests/permissions/test_programme_scope.py` checks every cell and a
    sibling programme of the same department. Granted by SA, SS, ACA.
  - Programme portal PR: the programme's report (`reports.department`, `reports.teachers`
    limited to the programme; saved snapshots stay by department), the department pages
    narrowed to the programme (`useDepartment` takes the department the server lists),
    `/programs/:id` (leaders appointed there, `LeadCard` shared with `/departments/:id`), the
    academic affairs home lists «برامج بلا رئيس» (no head of its own and no department manager).
  - Programme parity PR: `reports.admissions` (`program_ids`), the audit log
    (`AuditLog.program`, filed by `audit.services.record` from the target — `program_of` — or an
    explicit `program_id` for people: staff links, programme roles; older entries carry none and
    stay the department's) and results files (`ResultImportBatch.program`, scope `program`;
    `importer.validate_file(scope=…, program=…)`). Every DH/DS `dept` cell is now `prog` for
    PH/PS.
  - The public programme page names who leads it (`head` in `/api/public/programs/<code>`:
    its own head, else the department's manager, with consent; an object so the sample filter
    hides it).
  - Review of #296–#301 (owner, 2026-11-13: «review last changes then fix»): a deleted
    programme logs the head, supervisor and staff links that go with it
    (`organization.services.end_program_links`, entry `program.links_end`) — they went by
    cascade, unlogged; a programme's head addresses the programme's staff
    (`{"type": "program", "members": "staff"}`), and a department's staff audience holds its
    programmes' heads; a college-wide role that also heads a programme keeps its own nav and
    home (`COLLEGE_ROLES` in `lib/nav.ts`; «برنامجي» → `/programs/<id>`); a programme's results
    file names the programme; axe covers `/departments/1`, `/programs/1` and the programme
    head's pages.
  - Demo: `program.manager@` / `program.supervisor@demo.ecst.test` on the IT bachelor's.
  - Gotcha: local `backend/media` (198 MB) made a backup test take minutes — test settings now
    use an unused `MEDIA_ROOT`. A lazy route changes the address before it renders: in E2E wait
    for the new page before picking a control whose label also exists on the old one.
- **Roles, departments and staff review (owner, 2026-11-12; «راجع … قدّم خطة»، then «اوافقك
  ابدأ التنفيذ»)** — five PRs:
  - #290 the site rebuilds on writes that change who it shows: `add_member`/`remove_member`,
    `grant_role`/`revoke_role`, `set_active`, `delete_account` (they waited for the 6-hourly
    build). `rename_account` in `accounts/services.py` has no caller (renames go through
    `update_profile`).
  - #291 a department head is named only where their card shows: API `manager` needs consent
    and an active account (settles R34: hidden until consent); the site takes the head's name
    from the filtered faculty card (`lib/api.ts departments()`), so a sample («(مثال)» in the
    title — `lib/sample.mjs` drops the whole person) is named nowhere; «تصنيف الكوادر» shows
    `sample`. Seen on production: the demo head (title «(مثال) أستاذ مشارك») was missing from
    the staff but named in the header — it goes with `purge_demo`, or once the title is fixed.
  - #292 `teachers-directory` lists academic affairs with `kinds`; the add-member message
    names the role in Arabic and who grants it.
  - #293 matrix: `users.create` = `-` for academic affairs; `rbac.ACTIVATABLE_ACCOUNTS` keeps
    its disable/enable of teacher and TA accounts; a programme follows its department's
    leadership (no programme role); academic affairs teaches with «أستاذ» granted by the admin
    or supervisor (nobody grants themselves a role). docs/03 v2.6.
  - #294 `/departments/:id` (courses.view, scoped): details, programmes, staff, leadership;
    SA/SS/ACA appoint and relieve the head and supervisor from existing accounts there
    (`GET /api/v1/departments/{id}/leaders` + `/role-assignments`). Linked from «الهيكل
    الأكاديمي» («صفحة القسم», and «عيّن مديره ومشرفه» after adding one) and the academic
    affairs home. E2E `department-page.spec.ts`.
  Not decided: whether the department supervisor appears on the public department page (today
  only the head, teachers and TAs). Server check left: does a rebuild hook that arrives while
  `ecst-site-build` is running get lost (units are on the server, not in the repo)?
- **Phone checklist — links to the site from the installed app** (review 2026-11-12; the tests only
  check each link's address, never that a phone obeys it). Install the portal on the home screen,
  open it, tap «العودة إلى موقع الكلية» on the sign-in page and «تواصل مع القبول» on /track:
  1. iPhone/iPad, iOS 17+: the Safari app opens (not a sheet over the app). Note what happens
     when Safari is restricted under Screen Time — `x-safari-` has no fallback.
  2. Android, installed from Chrome: Chrome itself opens. Suspected (Chromium's
     external_intents README): Chrome keeps the `intent://` and loads the fallback inside the
     app's own window. Phase 2 (2026-11-12): the TEMPORARY page `/link-test` (system admin
     only; Settings ← «تجربة روابط الموقع من التطبيق المثبّت (مؤقت)») lists six forms
     (current, intent, intent with package=com.android.chrome, googlechrome://, x-safari-,
     new window). Waiting for the owner's answer per number (أ browser app / ب sheet over the
     app / ج replaced the app's page / د nothing). Then: put the winning form in
     `siteLinkFor()` (Chrome only; a new window elsewhere), add a fall-back to a new window
     when nothing opens within ~1s, and delete `routes/LinkTest.tsx`, its route, its
     `ROUTE_ACCESS` row, the Settings link and its test in `pwa.spec.ts`.
  3. A computer: a new browser window opens; the app's window stays the portal.
- **Staff review fixes** (2026-11-09; `fix/site-staff-review`): any staff account (not only
  teachers) may now choose to appear (`accounts.staff_profile.on_staff`, Settings card for all
  staff); a placed account that is no longer staff drops off (`content.staff.shown`); the people
  search needs 2 letters and matches names only; the edit panel lays its edits over the current
  placements; groups reorder by renumbering 1..n; the supervisor sees no delete buttons; the demo
  seed reuses a department of the same name (production «الطب» is M); a new engineering/medicine
  programme defaults to 5 levels in /system/structure. The page lives at `/site-staff` with its
  own sidebar link (#263).
- **Medicine has five levels** (owner, 2026-11-09; #261): MBBS was entered with four; data
  migration `organization/0007` raises it to 5 (semesters 9–10). Forms follow `levels_count`.
- **Add a student by hand, college-wide** (owner, 2026-11-08; `feat/students-add-college-wide`):
  «سجل الطلاب» (/students) has «+ طالب» → `/students/new` for `students.manage` holders with
  college scope (system admin, system supervisor, head registrar; they already held it in the
  matrix, only the page was missing). The form is shared with /department/students
  (`components/StudentForm.tsx`); the college-wide list groups programmes under departments and
  needs an explicit pick. Programme labels add the degree unless the name already says it.
- **Programmes, not departments** (owner, 2026-11-08): a department/specialisation is only a
  container; a student belongs to one programme, sees that programme, and staff address a
  programme's or a department's students (both exist in notifications/audience). Registration
  matches number + the programme picked by name (the code is only the internal key) + name.
  New students never self-verify until their record exists (admission → `register_applicant`,
  or added by hand/import). **Master's** (owner, decided): a graduate who continues to a master's
  is added by hand on a new record with a **new** university number (numbers never repeat —
  owner's decision). Registering on it with their own email **moves their account** to the new
  record (`accounts/services._request_move`/`_move`): only from a graduated/withdrawn record with
  the same name and an active account. Review fixes (`fix/account-move-review`): an email other
  than the new record's official one waits for approval (`RegistrationRequest.moves_account`,
  card «نقل حساب خريج»; reject keeps the account where it was); a move with no card notifies the
  department; the old record gets `account_moved_to` and is never offered an account again.
  `/students/new` is for college-scope `students.manage` only (`canEverywhere`).
- **Production department merges** (owner clicks «دمج القسم» in /system/structure, says «تم»):
  11 left — into تقنية المعلومات: نظم المعلومات، دبلوم تقنية معلومات، دبلوم نظم المعلومات،
  دبلوم شبكات الحاسوب؛ into علوم الحاسوب: علوم الحاسوب الشرف؛ into إدارة الأعمال: العلوم
  الإدارية، نظم معلومات إدارية، محاسبية، مصرفية، دبلوم تقنية معلومات محاسبية مصرفية، الاقتصاد
  والعلوم المصرفية. Production terms: rename «خريف/ربيع» to «الفصل الدراسي الأول/الثاني» there.

## Waiting on the owner

1. Whether the department supervisor shows on the public department page (review 2026-11-12).
   Production: press the 11 merges first, then appoint each programme's head from its page
   (a merge deletes the merged department's role assignments).
2. docs/03 wording (recommend: edit the doc): site manager reads cycles/intakes (D7); academic
   affairs hides a staff photo/qualification; head registrar deletes a cycle/intake without
   applications.
3. CSP for site and portal (R56): a line in `/etc/caddy/ecst.caddy` (the owner runs it), start
   with `Content-Security-Policy-Report-Only`.
4. Server: done (read-only checks, restore rehearsal: the 11 merges are safe to press). Left: a
   real `OPS_ALERT_EMAIL`; before `purge_demo`, create the real admin and keep wanted media.
   R92: two font weights on first load? a resized-logo endpoint for the portal?
5. Production content: publish the college admission form (blocks applying); move the 15
   programmes entered as departments and delete the empty ones; the duplicate IT diploma;
   2027/2028 year and terms; phone/email/address/hours in site settings (contact page and
   footer show them once filled); a hero image without text; «عن الكلية», full regulations,
   study plans, department descriptions.

## Decisions made (don't revisit)

- docs/03 wins conflicts; D20 (department dashboard: additions only); no Docker, no Zustand.
- Structure: a programme moves department only with no students, courses or applications; a
  code change writes CMS redirects; stopped programme/department takes no applications.
- Announcements: addressing an audience is not owning it — sys all, sm the college's, em event
  ones and own, hreg/aa own. Media: em changes/deletes own uploads; in-use picture → 409.
- Photos: JPEG/PNG/WebP only (`Image.open(formats=…)`), WebP needs RIFF+WEBP, ≤ 50 Mpx; public
  photo only while on «الكوادر»; cache 5 min.
- Site rebuild debounce 30 s; structure writes trigger it.
- Admission form: conditions name an applicant field above; `university_number` is staff/
  release, ≤ 30 chars, unique across applications, frozen after registration.

## Gotchas

- Merge one PR, wait for `main`'s CI, then the next (CI cancels the previous main run; the server
  deploys only a commit whose CI passed). Chained watcher: `.scratch/merge-when-green.sh <n>`
  (the session scratchpad gets wiped; a copy lives in `.scratch/`). `gh pr merge` GraphQL errors
  → `gh api -X PUT repos/…/pulls/<n>/merge -f merge_method=merge`.
- Parallel PRs that add to `backend/locale/ar/LC_MESSAGES/django.po` conflict: merge `main` in,
  keep both sides, rebuild the `.mo` with `msgfmt`.
- CI infra failures (GitHub API timeouts installing tools) → `gh run rerun <id> --failed` after
  the run completes.
- Fix work in separate worktrees (`git worktree add ../ecst-wt-<name> origin/main`, then
  `uv sync` / `pnpm install --frozen-lockfile --prefer-offline && pnpm api:generate`) so a long
  baseline in the main checkout isn't disturbed.
- E2E on ports 8011/5184/4332 (8001 belongs to another project); `E2E_BOOT_MS=480000` under load.
- Local Postgres stops between sessions: `brew services start postgresql@16`.
- **A migration that changes rows and then adds a constraint or index fails on PostgreSQL when
  the table has rows** («cannot CREATE INDEX … pending trigger events»): CI and the suites
  migrate an empty database and pass. `academic/0006` stopped every production deploy from #296
  until #300 (it rolled back whole; the old release kept running). End the data step with
  `SET CONSTRAINTS ALL IMMEDIATE` on PostgreSQL, and test it over rows through the executor
  (`academic/tests/test_migration_with_rows.py`). After merging a migration, confirm the deploy
  on the server — a green `main` does not mean deployed.
- Old probes R03/R11 (review-2026-10-08) still "pass": they inject a write after the locked
  re-read, which real locking prevents — not a regression; their regression tests pass.

## Verify

- Backend: `cd backend && uv run pytest` and `DATABASE_URL=postgres:///ecst uv run pytest`.
- Frontend: `pnpm typecheck && pnpm test && pnpm build`; `pnpm lint:ui`; `pnpm format:check`.
- Baseline: `bash scripts/qa/run.sh <dir> lint migrations openapi typecheck backend-sqlite backend-pg frontend lint-ui build seo scripts audit pip-audit e2e` (`QA_PG_URL=postgres:///ecst`).

## Owner's standing rules

- One branch/PR per change; merge when CI is green; never force-push or rebase.
- RBAC in `accounts/rbac.py`; every new endpoint gets a permission-matrix row; writes audited.
- Responsive at 390 and 1280 (`responsive-page` skill).
- Never read or repeat the demo password, `/opt/ecst/env` values or the SMTP key; never touch
  other projects on the shared VPS; no server address in this public repository.
