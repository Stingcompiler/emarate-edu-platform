# منطق الأعمال — BUSINESS_LOGIC.md

> المرجع الذي تُقاس عليه «القاعدة 1» في هذه المراجعة: كل قاعدة هنا يجب أن تبقى كما هي بعد الإصلاحات.
> لكل قاعدة: سلوكها الحالي، ومكانها في الكود، والاختبار الذي يثبّتها (أو «NO TEST»).
> المصدر: قراءة كاملة للكود في `backend/` بتاريخ 2026-12-16 (فرع `review/auto-2026-12-16` قبل أي تعديل)،
> مع تحقق يدوي من عيّنة (معدل GPA، عدد النسخ الاحتياطية، خصم التأخير). الصلاحيات التفصيلية لكل دور
> في `docs/roles-matrix.md` (مصفوفة المالك) ولا تُكرَّر هنا.
> الأوصاف بالإنجليزية لأنها تشير مباشرة إلى أسماء في الكود.


This is a read-only inventory. Nothing was modified. Paths are relative to `/Users/musab/Desktop/emarate-edu-platform/backend/`. A test is named as "pinned by" when grep found a test that exercises the behaviour.

## 1. Accounts, roles and authentication

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Role kinds | Registrar, dept manager and dept supervisor are tied to a department. Programme manager and programme supervisor are tied to a programme. All other roles are college-wide. | accounts/rbac.py:57-62 | accounts/tests/test_rbac.py (scoped/college-wide tests) |
| Scope resolution | `scope_for`: a college-wide role returns `everything`. Dept roles add their departments and programme roles add their programmes. A programme-scoped role is refused when no programme_id is given. | rbac.py:369-400, 467 (`scope_for`), 488 (`can`) | test_rbac.py; tests/permissions/* |
| Supervisor never deletes | system_supervisor gets every admin capability except `*.delete`, `records.delete*` and ADMIN_ONLY (backups.download/restore, deletions.approve_records). `deleting=True` ignores that role, except for UNLINKING caps. | rbac.py:268-279, 324, 467 | test_rbac.py::test_supervisor_is_manager_without_delete; content/tests/test_deletion_requests.py::test_the_system_supervisor_never_deletes |
| Programme inherits dept caps | Programme manager/supervisor hold the PROGRAMME_CAPABILITIES of dept manager/supervisor, inside their programme only. | rbac.py:283-322 | tests/permissions/test_programme_scope.py |
| Grant table | Admin grants every role. Supervisor grants every role except admin/supervisor. Head registrar grants registrar. Academic affairs grants dept/prog manager and supervisor, teacher and TA. | rbac.py:329 (`GRANTS`), 510 | test_auth.py, test_rbac.py, test_accounts.py::test_role_counts_follow... |
| Account creation/activation | Only admin and supervisor create staff accounts, never students; the supervisor cannot create top roles. Academic affairs may only disable/enable teacher and TA accounts. | rbac.py:345-358 | test_auth.py::test_academic_affairs_creates_no_accounts... |
| Grant constraints | A user cannot grant a role to themselves (admin excepted). The student role cannot be granted. A student account cannot hold a staff role. Each role needs the right dept/programme binding. A duplicate grant returns 409. | accounts/services.py:1096 (`grant_role`), 1078 (`_check_department_rule`) | test_rbac.py::test_appointment_rules/test_scoped_role_requires_department; test_hardening.py::test_no_self_grants... |
| Not above me | A non-admin cannot change accounts that hold admin or supervisor roles. | services.py:1330 (`_not_above`), 1339 (`set_active`) | test_accounts.py::test_set_active |
| Password validators | Django defaults: similarity, minimum length 8, common passwords, all-numeric. | config/settings/base.py:96 | test_auth.py::test_a_user_changes_their_own_password |
| Change password | Wrong current password → 400. New password equal to current → 400 `same_password`. Validators run. All refresh tokens are revoked and must_change is cleared. | services.py:881 | test_auth.py::test_a_user_changes_their_own_password |
| Admin reset | Temporary password of 12 chars with no look-alike characters, mixed case plus a digit. Sets must_change_password and revokes sessions and unused invitations. Not allowed on yourself or on an inactive account. | services.py:835, 851 | test_auth.py::test_the_admin_resets_a_users_password |
| Login lockout | Identifier is an email or a university number (cleaned, case-insensitive). Lock after 10 failures for 15 min, counted per account. Unknown identifiers spend the same hash time. Correct password on a pending account → 403 `pending_approval`. | services.py:747; settings base.py:288-289 | test_auth.py::test_lockout_after_repeated_failures; test_hardening.py::test_lockout_is_per_account_not_per_identifier |
| OTP | 6 digits, HMAC-hashed, TTL `otp_ttl_minutes` (default 10), max `otp_max_attempts` (default 5). Attempts are counted atomically and a code is consumed once. | accounts/otp.py:32, 45; organization/models.py:94-95 | test_hardening.py::test_otp_attempts_count..., test_a_code_is_consumed_once; test_registration.py::test_wrong_codes_lock_the_request |
| Password reset | Same response whether or not the email exists. Uses the latest PASSWORD_RESET code, then validators, then revokes tokens. | services.py:798, 809 | test_auth.py::test_forgot_password_is_uniform, test_password_reset_signs_out_everywhere |
| Staff invitation | Activation token valid 7 days, single use. | services.py:44, 1034, 1044 | test_auth.py::test_staff_account_invitation_and_activation; test_hardening.py::test_a_disabled_account_cannot_use_its_invitation |
| Registration lookup | Number (cleaned, case-insensitive), programme code (casefold) and name (Arabic or English, spelling folded, spaces ignored) must match. Each mismatch is named on its own field. | services.py:54 (`_lookup`), 85; core/text.py:25, 55 | test_registration.py (wrong_detail, name spacing, number typed, english name) |
| Registration gates | 409 if the record already has an account or a pending one, or a move is pending. Record must be ACTIVE and not archived (account moved). | services.py:125 | test_registration.py::test_registered_student_cannot_register_twice, test_a_record_off_the_rolls..., test_an_archived_record... |
| Approval need | Approval is needed when `student_registration_requires_approval` (default True) and the email ≠ the record's official email. Otherwise the account is active at once with the STUDENT role. The official address is emailed when a different email registers. | services.py:301 | test_registration.py::test_official_email_activates_immediately, test_other_email_waits..., test_approval_switch_off..., test_an_account_with_another_email_alerts... |
| Approve/reject | Approve activates the user, adds the STUDENT role, marks the application ACTIVATED and applies the semester. Reject deletes the pending user and frees the record. Stale requests → 409. | services.py:529 | test_registration.py::test_rejection_frees_the_record, test_a_stale_rejection... |
| Account move | A graduate's/finished record's account moves to the same person's new record (e.g. master's). The old record is archived for good. | services.py:390, 410, 437, 502 | test_registration.py (move tests 549-884) |
| Identity report | A student reports an account taken on their number. Upholding frees the record and closes pending items. | services.py:611, 647 | test_registration.py::test_a_stolen_record_is_reported_and_freed (+5) |
| Profile photo | Allowed: jpg/png/webp, ≤3 MB, ≤50 Mpx. Stored as 512×512 WebP at q82. | accounts/photos.py:28; accounts/profile.py:174 | test_photo_hardening.py |

## 2. Students

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| University number format | Auto-issued as `YY-<DEPTCODE>-NNNN`, with a sequence per (college, year, dept code) that skips numbers already taken. | students/services.py:26 | students/tests/test_manage.py::test_manager_adds_a_student_with_a_new_number |
| Number cleaning | Arabic/Persian digits become ASCII. Spaces and Cf/Cc characters are removed. Lookups are case-insensitive. | core/text.py:40 | core/tests/test_clean_number.py; results/tests/test_number_case.py |
| Manual number case | Write serializer upper-cases the number. The importer stores it as typed. | students/serializers.py:83; importer | test_importer.py::test_an_import_stores_the_number_as_a_student_types_it |
| Number frozen | The number cannot change once the record has an account. Numbers are unique. | services.py:95 | test_manage.py::test_number_is_fixed_once_the_student_has_an_account |
| Level/semester bounds | Level runs 1..program.levels_count (DB 1–10). Semester is 1 or 2. Default is the current term's order, or 1 if none. | services.py:49, 59, 67; models.py constraints | test_manage.py::test_level_must_fit_the_program; test_semester.py |
| Name sync | Editing the record's name updates the linked user's name. | services.py:95 | test_manage.py::test_a_corrected_name_reaches... |
| Delete guard | Refused (409 `has_history`) if the student has an account, enrollments, results or exam attempts. | services.py:142 | test_manage.py::test_only_the_manager_deletes_and_only_without_history |
| Status values | active/suspended/graduated/withdrawn. Student affairs may only toggle active↔suspended, and a reason is required; a graduated or withdrawn record is refused (409 `finished_record`, L1-009, owner 2026-12-16). | models.py:15; student_affairs/services.py:345 | student_affairs/tests::test_student_status, test_student_affairs_never_moves_a_finished_record |
| Promotion step | Semester 1 → (level, 2). Semester 2 → (level+1, 1). Last semester stays. Only ACTIVE students move, minus any excluded. | students/promotion.py:28, 121 | test_promotion.py::test_preview_says_where_each_goes, test_promote_moves_everyone_on_once |
| Promotion once per term | Runs once per term per department or college. A college run skips departments already promoted. An empty scope records nothing. No current term → 400. | promotion.py:44, 64, 121 | test_promotion.py (all 7) |
| Plan semester | Plan semester N → level (N+1)//2, semester 2-N%2. Valid range is 1..2×levels_count. | students/placement.py:23, 32 | accounts/tests/test_registration_semester.py; test_semester.py::test_a_programmes_semesters_are_twice_its_levels |
| Asked / may change | Student is asked for a semester when `registration_requires_semester` and it was never chosen. A change is allowed once per term when `students_change_semester` is set. | placement.py:49, 57 | test_registration_semester.py::test_a_student_changes_once_a_term... |
| Courses follow place | Auto-enrols the student in the current term's courses for their level/semester. Drops BULK/AUTO enrolments from other levels unless they are manual or have work. | placement.py:85, 141 | test_registration_semester.py::test_the_pick_places..., test_a_course_with_the_students_work... |
| Import file | Max 10,000 rows and 5 MB. CSV/XLSX. Required columns: number, Arabic name, programme. National ID stored only as HMAC. Preview → commit/reject. | students/importer.py:36-37, 169, 373, 440 | students/tests/test_importer.py (16 tests) |

## 3. Admissions

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Status machine | draft→submitted→under_review⇄missing_documents. under_review→eligible→accepted/waitlisted/rejected. waitlisted→accepted/rejected. accepted→registered→activated. Withdrawal allowed from any pre-acceptance state. | admissions/services.py:59-77 | test_admissions.py::test_full_journey |
| Who moves | Reviewer = `admissions.review` in the dept. Decider = `admissions.manage`, or a reviewer when `delegate_decisions_to_registrars` is on. | services.py:83-105 | test_admissions.py::test_withdraw_delegation_and_expiry |
| Missing-docs note | Moving to missing_documents requires a note, which is emailed to the applicant. Accept/reject/waitlist record the decider and send an email. | services.py:792 | test_admissions.py::test_full_journey |
| Stale decision | Re-checked under a lock; a stale move → 409. | services.py:792 | test_a_stale_decision_cannot_overwrite_a_final_one |
| Applying limits | One open application per programme per cycle. At most `max_applications_per_cycle` (default 3). Intake must be accepting. | services.py:478; models.py:91 (`accepting`) | test_admissions.py::test_limits_duplicates_and_windows; test_intake_rules.py::test_a_stopped_programme... |
| Intake open | Open only when is_open, cycle active, programme and dept active, and now ∈ [opens, closes). | admissions/models.py:91 | test_intake_rules.py |
| Reference no. | `APP-YYYY-NNNNNN`, retried up to 5 times on collision. | services.py:474 | NO TEST (format) |
| Applicant edits | Allowed only in draft or missing_documents. Staff/release fields are refused. Unknown keys are dropped. | services.py:541 | test_form_rules.py::test_the_applicant_never_sees_or_writes_staff_fields; test_form_review_2026_11.py::test_answers_outside_the_form... |
| Answer validation | Type-checked before rules: text, bool/consent, date YYYY-MM-DD, phone, year 1900..now+10, money ≥0 with ≤2 decimals, number, multiselect. Conditional (show_if) fields. | services.py:318, 349 | test_form_rules.py::test_answers_are_checked_by_type... |
| Upload rules | pdf/jpg/jpeg/png, ≤10 MB. A form field may narrow these limits but never widen them. One file per doc type; a new upload replaces the old. | services.py:586-640 | test_form_rules.py::test_a_file_field_can_narrow...; test_admissions.py::test_replacing_a_document... |
| Submit | Needs a name, plus an email or phone, plus required answers and documents. Draft → submitted. Missing_docs → under_review. Notifies dept registrars, falling back to the head registrar if the switch is on. Idempotent. | services.py:645, 651 | test_admissions.py::test_full_journey, test_a_department_without_registrars... |
| Register applicant | Head registrar only. Accepted → StudentRecord with level 1, semester 1|2, the typed number or an issued one. Status becomes REGISTERED and the number is emailed. | services.py:1041 | test_admissions.py::test_full_journey; test_form_review_2026_11.py::test_the_university_number_is_bounded... |
| Activation | Account creation marks the application ACTIVATED. | services.py:1099 | test_admissions.py |
| Expiry | Submitted/under_review applications expire when the cycle closed more than 30 days ago. A decision made meanwhile is kept. | services.py:1114, 1125; tasks.py:5 | test_withdraw_delegation_and_expiry; test_an_application_decided_after_the_expiry_job... |
| Seats left | Public catalogue shows capacity minus applications not in draft/withdrawn/rejected/expired. **Display only; not enforced.** | organization/public.py:190-221 | organization/tests/test_public_catalogue.py |

## 4. Academic and enrolment

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Single current term | At most one term has is_current. Term order is 1 or 2. ends_on > starts_on. | academic/models.py:32-61 | academic/tests/test_academic.py::test_set_current_term |
| Enrol | Only ACTIVE students, never into a CLOSED offering. Actor must see the student. Already active → 409. A dropped enrolment is re-activated. | academic/services.py:201 | test_enrollment.py::test_enroll_and_drop, test_suspended_student_cannot_be_enrolled |
| Drop | Only an active enrolment, and only by a role that manages the student. | services.py:234 | test_enrollment.py::test_enroll_and_drop |
| Bulk enrol | Active offerings of (term, level, `default_term_order == term.order`) × ACTIVE students of (programme, level, semester = term.order). Idempotent. Dept-wide courses are included only for dept-scoped actors. | services.py:257 | test_enrollment.py::test_bulk_enroll_is_idempotent, ...takes_only_the_terms_semester |

## 5. Learning (lectures, assignments)

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Late window | Before opens_at → 400. After due with policy `none` → `deadline_passed`. After late_until → closed. Otherwise the submission is marked late. | learning/services.py:478 | test_learning.py::test_deadline_policies |
| Late config | A policy other than `none` requires late_until ≥ due. | serializers.py:226 | exams/tests/test_review_2026_11.py::test_late_work_needs_an_end_date |
| Late penalty | `final_score = score × (100−pct)/100`, ROUND_HALF_UP to 0.01, applied only for late + `penalty` policy. Computed on read, not stored. | learning/models.py:269 | test_learning.py::test_deadline_policies (10→8.00) |
| Submission rules | Only allowed types. Must not be empty. Resubmission only if allowed and not yet graded (approved). Every submission creates a version. | services.py:564 | test_learning.py::test_submit_resubmit_and_grade, test_submission_rules |
| Rule grading | Rules submitted/on_time/min_files/has_link/min_words add points, capped at max_grade. The result is a SUGGESTED grade and never overwrites an approved one. | services.py:642 | test_learning.py::test_rule_grading_is_a_suggestion...; core/tests/test_concurrency_review_2026_11_15.py |
| Manual grade | Score must be 0..max_grade. Stored as APPROVED and the student is notified. TAs grade only if allowed. | services.py:681, 725 | test_learning.py::test_ta_grades_only_when_allowed |
| Publish assignment | Needs submission_types. Notifies on draft→published. | services.py:355 | test_drafts_are_hidden_and_publish_needs_submission_types |
| Upload limits | Lecture files ≤100 MB. Submission files ≤50 MB. | learning/access.py:148,156 | test_learning.py::test_unsafe_uploads_are_rejected |
| Suspension | A suspended student loses the course space; reinstatement restores it. | access.py | test_learning.py::test_suspension_closes_the_learning_space... |

## 6. Exams

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Publish checks | Needs ≥1 question and every question valid. pass_marks ≤ total. Duration ≤ the open window. | exams/services.py:127, 146 | test_exams.py::test_builder_permissions_and_publishing |
| Lock after publish | Questions change only while the exam is a draft. Closed/archived exams cannot be edited. Delete refused if attempts exist. | services.py:40, 50, 193 | test_review_2026_11.py::test_a_published_exams_questions_are_locked; test_exams.py::test_questions_lock... |
| Start attempt | Resumes an open attempt. Exam must be published and within the window. Attempts used < max_attempts (default 1). Deadline = min(start+duration, closes_at). Optional shuffling of questions and choices. | services.py:214 | test_exams.py::test_student_takes_the_exam, test_window_and_other_courses, test_no_backtrack_and_shuffle |
| Save answer | Only while in progress and ≤ deadline + grace (default 30 s). Student must be ACTIVE and actively enrolled. no-backtrack refuses earlier positions. | services.py:272, 295 | test_time_limits_are_the_servers; test_a_suspended_student...; test_a_withdrawn_student... |
| Single choice | Exactly one correct choice required. All marks or 0. | question_types.py:46 | test_exams.py::test_student_takes_the_exam |
| Multiple choice | Exact match earns full marks. With `partial`: share = (right−wrong)/#correct, floored at 0. No correct choice → 0. | question_types.py:72 | test_exams.py (partial); test_review_2026_11.py::test_a_multiple_question_without_a_right_choice... |
| True/false; fill-blank | Fill-blank answers are compared after NFKC, lowercasing, stripping Arabic diacritics and tatweel, and folding أإآٱ→ا, ى→ي, ة→ه. Marks rounded HALF_UP to 0.01. | question_types.py:108, 129, 136 | test_exams.py::test_arabic_answers_are_normalized |
| Written | short_answer ≤1000 chars, essay ≤10000. A blank answer scores 0. Otherwise it needs manual grading. | question_types.py:157, 176 | test_exams.py::test_student_takes_the_exam |
| Score/pass | Score = sum of marks. passed = None while any answer needs manual grading, else score ≥ pass_marks. A manual mark survives regrading. | services.py:343, 365 | test_student_takes_the_exam |
| Submit | Idempotent. Late (past deadline+grace) is recorded as `auto_submitted`. | services.py:381 | test_time_limits_are_the_servers |
| Auto-close (beat/min) | Auto-submits overdue attempts; one failure does not stop the rest. Closes published exams 5 min after closes_at. | services.py:423; tasks.py:5 | test_review_2026_11.py::test_one_failing_attempt...; test_exams.py |
| Manual close | Auto-submits running attempts. Invalidated attempts are kept. | services.py:168 | test_close_submits_running_attempts; test_closing_the_exam_keeps_an_invalidated_attempt |
| Extend/reopen/invalidate | Extend only a running attempt. Reopen only a submitted one, with a reason, and no other attempt running. Invalidate requires a reason and sets passed=False. | services.py:450, 468, 496 | test_monitor_extend_reopen_invalidate_and_stats |
| Manual grade | Marks 0..question marks. Only after submit, never on an invalidated attempt. | services.py:516 | test_a_grade_from_a_stale_copy... |
| Result visibility | immediate / after_close (closed or past closes_at) / manual (`results_released`). | services.py:552 | test_visibility_modes |
| Stats | Average to 2 dp, median, pass rate over decided attempts, per-question correct rate excluding ungraded answers. | services.py:563 | test_student_takes_the_exam; test_monitor... |
| Blur/offline signals | Counted on the attempt while it is in progress. | services.py:332 | test_exams.py (`/signal`) |
| 1-hour reminder | Students are notified once when an exam opens within the hour. | exams/tasks.py:12 | **NO TEST** |

## 7. Results

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Default scale | A≥85 (4.00), B+≥75 (3.50), B≥70 (3.00), C+≥65 (2.50), C≥60 (2.00), F (0). Per-programme scale, else the college default, else these defaults. Only one default row allowed. | results/models.py:16, 53, 61, constraint ~41 | test_results.py::test_gpa_uses_credit_hours_and_program_scale, test_only_one_default_grading_scale |
| Import row rules | Score 0..100, required unless status is absent/withdrawn/incomplete. Status accepts Arabic or English words. A letter given must match the scale. Status derived: F → fail, otherwise pass. Student must be enrolled (not dropped). No duplicate in the file. An existing result → error ("request a correction"). | results/importer.py:55, 81, 159-196 | test_results.py::test_letter_must_match..., test_existing_results_need_a_correction |
| Batch lifecycle | validated/has_errors → committed (CREATE rows only; a race → 409) → published ⇄ unpublished. Only uncommitted batches can be deleted, and not by a supervisor. Publishing notifies students (in-app, push, email). | results/services.py:47, 85, 130 | test_results.py::test_import_preview_commit_publish, test_delete_needs_an_uncommitted_batch... |
| Dept scope | A batch stays within the uploader's department or programme. | services.py:36 | test_results.py::test_department_uploads_stay_in_the_department |
| Correction | Needs a reason. A score re-derives letter, points and pass/fail. absent/withdrawn/incomplete clear the score. pass/fail without a score → 400 on `score` (L3-003, owner 2026-12-16). No-op → 400. One pending correction per result. | services.py:154 | test_results.py::test_corrections_need_academic_affairs, test_a_pass_or_fail_correction_needs_the_score, test_a_status_only_correction_still_clears_the_score |
| Correction decision | `results.approve` only. Rejection needs a note. The requester cannot decide their own request. Approval applies the values, bumps version and notifies if published. | services.py:193 | test_corrections_need_academic_affairs; test_a_second_decision... |
| GPA | Σ(points×credit hours)/Σ credit hours over **pass/fail only**, ROUND_HALF_UP to 0.01. Null when there are no credits. A term's GPA uses all its rows. Cumulative GPA covers the shown rows with **each course once, by its latest pass/fail attempt** (term that starts last, then the higher id) — L3-004, owner 2026-12-16; before, a retake counted twice. | services.py `_gpa`, `latest_attempts` | test_gpa_uses_credit_hours_and_program_scale, test_gpa_leaves_out_absent_withdrawn_and_incomplete, test_a_retaken_course_counts_its_latest_attempt_only, test_two_attempts_in_one_term_count_the_later_one |
| Student view | Published results minus terms hidden by TermResultRelease (all or programme). Display toggles for score/letter/points/GPA. `history_open=False` shows only the latest term. | services.py:268, 340; models.py:222, 236 | test_results.py::test_display_rules (history_open **NO TEST**) |
| Plan progress | Required vs earned hours per (level, semester) from the programme's plus the department's shared active courses. Published, released courses each count once, if their latest pass/fail attempt is a pass (L3-004). Null if there are no courses. | services.py:275 | test_plan_progress_per_level, test_plan_progress_is_null_without_courses |
| Transcript | Staff view of all published results, oldest first. Ignores display settings. Per-term GPA and credit hours, cumulative GPA, earned hours (each course once, if its latest pass/fail attempt passed; L3-004). | services.py:371; reports/views.py:432 | reports/tests/test_reports.py; test_number_case.py |
| CSV export | UTF-8 with BOM. Arabic headers: number, name, code, course, score, letter, points, status, published (نعم/لا). Requires results.view or being a teacher. | results/views.py:197 | test_results.py::test_teachers_see_their_courses_and_export |

## 8. Content and site

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Who may announce | Admin/supervisor: anything. Site manager: college scope. Head registrar: students audience, not an offering. Academic affairs: staff audience, college or dept. Dept roles: non-public in scope. Dept manager: dept-public news. Teacher (or TA if `ta_can_notify`): offering students. | content/services.py:55, 75, 105 | test_content.py::test_announcement_scopes_and_feed |
| Delete narrower than write | Supervisors and TAs never delete. A teacher deletes only their own course announcement. Roles are not combined. | services.py:82, 132 | test_deleting_announcements_is_narrower...; test_two_roles_do_not_add_up... |
| Live window | Shown when published, publish_at ≤ now, and expires_at > now. | services.py:170 | test_content.py |
| Deletion requests | Admin, and the site manager for announcements, delete at once. Others file a request (one pending per object) and approvers are notified. A different approver decides; approval deletes. | content/deletions.py:25, 40, 100 | test_deletion_requests.py (7 tests) |
| Record deletion | Requests to delete students/courses/programmes are decided by the admin only. Approval goes through a form that requires typing a confirmation text and the admin's own password, then deletes with all dependants and audits it. | deletions.py:165-260; core/deletions.py:228; core/deletion_views.py:165-174 | test_record_deletion_requests.py; core/tests/test_delete_with_everything.py, test_delete_program.py |
| HTML sanitising | Allow-listed tags and blocks. Links/images must use safe URLs or our own media. | content/sanitize.py:46, 74 | test_content.py::test_pages_are_sanitized...; test_hardening.py::test_page_links_stay_on_safe_targets |
| Site rebuild | Debounced 30 s. The https hook only. | services.py:244 | test_content.py::test_publishing_asks_for_one_debounced_rebuild |

## 9. Notifications

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Channels | Default in-app + push. In-app is always added. | notifications/services.py:29 | test_notifications.py |
| Preferences | Email is on by default only for RESULTS and ACCOUNT. ACCOUNT notices always reach the inbox. The sender is excluded. Fan-out is idempotent. | services.py:25, 138, 142 | test_preferences_steer_channels, test_fan_out_is_idempotent |
| Sender audiences | Teachers reach their courses (TAs only if allowed). Dept and college roles reach their scopes. | audience.py:149 | test_teachers_cannot_reach..., test_ta_needs_permission, test_department_roles_and_college_roles |
| Outbox retry | Up to 5 attempts, backoff 1/2/4/8 min, then FAILED. A cancelled email is skipped. | tasks.py:11, 37 | test_outbox_retries_then_gives_up |
| Due reminder | 24 h before the deadline, once, to students who have not submitted. | tasks.py:76; events.py | test_due_reminders_skip_submitters_and_run_once |

## 10. Inquiries

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Status machine | new→any. in_progress→waiting/resolved/closed. waiting→in_progress/resolved/closed. resolved→in_progress/closed. closed→in_progress. Resolving sets resolved_at. | inquiries/services.py:32, 152 | test_inquiries.py::test_general_inquiry... (409 on a bad move) |
| Routing | Admission/programme questions go to dept registrars, or the head registrar if no dept. Others go to the site manager. Department is dropped for non-admission types. | services.py:57, 88, 101 | test_admission_inquiries_route...; test_general_inquiry... |
| Contact | Email or phone required. Phone normalised to E.164 with default region SD. Reference `INQ-YY-XXXXXX`. | services.py:41, 53, 101 | test_contact_matching_and_validation |
| Reply | Email reply is queued, sets first_response_at, and moves new→in_progress. WhatsApp produces a wa.me link logged as a note. | services.py:169, 200 | test_general_inquiry... |
| Assign | Only to handlers. | services.py:228 | test_assign_only_to_handlers |

## 11. Student affairs

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Regulations | Only drafts can be edited or deleted. Publishing needs a body or a PDF, supersedes the replaced version and notifies students. A new version numbers as int+1 (or `x.1`). Acknowledgement is unique and only when required. | student_affairs/services.py:43-148 | test_student_affairs.py::test_regulation_lifecycle, test_only_an_unpublished_draft_is_deleted |
| Regulation file | PDF only, ≤20 MB. Case attachments ≤20 MB. | student_affairs/access.py:45, 54 | test_regulation_pdf_is_readable_once_published |
| Cases | open → decided → closed ⇄ reopened (back to decided or open). A closed case must be reopened before deciding. effective_to ≥ effective_from. Publishing to the student happens once and notifies them. | services.py:162-270 | test_cases (date-order check **NO TEST**) |
| Misconduct | Reported by the course's teacher or a manager. Student must be in the course; the attempt must match. Student affairs is notified. Can be resolved once, optionally converted to a case. | services.py:275, 312 | test_misconduct_reports; exams test_misconduct_report_can_link_an_attempt |

## 12. Files

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Type allow-list | The extension must be in KINDS and in the purpose's list. The magic signature must match (webp needs RIFF+WEBP). Text files may not contain NUL. The MIME type comes from the table. | files/validation.py:22, 73 | test_learning.py::test_unsafe_uploads_are_rejected; test_photo_hardening.py |
| Size / zip bomb | Size ≤ max_mb. Zip ≤5000 entries and an expansion ratio ≤20×. | validation.py:61-110 | files/tests/test_files.py::test_size_limit, test_zip_bombs_are_rejected |
| Signed links | Download links expire after 10 min. | files/services.py:27 | test_learning.py::test_expired_link_is_refused |
| Trash | Local disk: deleted at once. Bunny: held `FILES_KEEP_DELETED_DAYS` (30) and then purged. Empty names and folders are never deleted. Unfinished uploads are removed after 24 h. | files/trash.py:40, 57, 71 | test_bunny_storage.py (deleted-file and unfinished-upload tests) |

## 13. Audit and backups

| Rule | Behaviour | Where | Pinned by |
|---|---|---|---|
| Audit record | Every write records actor, action, target, old/new, IP and UA. Filed under the department and the target's programme. | audit/services.py:48, 65 | audit/tests/test_audit_domains.py, test_department_view.py |
| Who reads audit | Dept/programme roles read their work, not administrative kinds. IP is visible to the admin only. | audit/views.py | test_department_view.py |
| Backups | Encrypted (Fernet, sealed chunks). Keeps the newest `BACKUP_KEEP` (8). Files are 0600. Off-server copy when configured. | core/backups.py:368, 423; core/tasks.py:30 | core/tests/test_backups.py |
| Download/restore | Admin only. Needs the admin's own password. The file password is at least 10 chars. | core/backups.py:562; organization/backups.py:213 | test_backups_page.py, test_restore_safety.py (min length **NO TEST**) |

## Rules with no test

1. Exam 1-hour start reminder (`exams/tasks.py:12 remind_exams_starting`).
2. GPA leaves out absent/withdrawn/incomplete results (`results/services.py:255`). The formula is tested; the exclusion is not.
3. `ResultDisplaySettings.history_open=False` shows only the latest term (`results/services.py:350`).
4. Student case `effective_to ≥ effective_from` validation (`student_affairs/services.py:193`).
5. Application reference format `APP-YYYY-NNNNNN` (`admissions/services.py:474`).
6. Backup download password must be at least 10 characters (`core/backups.py:562`, `organization/backups.py:213`).

## Behaviour worth keeping exactly during the refactor

These are current behaviours, not bugs to fix:
- The late penalty is computed when read (`final_score`) and never stored.
- Intake capacity is only displayed (`seats_left`); applications are not refused when it is reached.
- Cumulative GPA and earned hours count a retaken course once, by its latest pass/fail attempt (L3-004, owner 2026-12-16 — this replaced the earlier rule where a retake in another offering counted twice).
- A university number typed by staff is upper-cased; an imported number keeps the case it had in the file.
