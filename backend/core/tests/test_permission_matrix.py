"""Every /api/v1 endpoint × every role (docs/03 §7).

READS lists who may read each endpoint; the rest must get 403 (or 404 when the
object is outside their scope). Endpoints whose rules are about writes are
tested in the module named in COVERED_ELSEWHERE. A new endpoint without a row
in either table fails ``test_every_endpoint_has_a_row``.
"""

from __future__ import annotations

import importlib

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import URLResolver

from academic.models import Enrollment
from accounts.models import IdentityReport, RegistrationRequest, User
from accounts.rbac import Role
from audit.models import AuditLog
from students.models import StudentImportBatch

R = Role
EVERYONE = frozenset(Role)
# A programme's head and supervisor: inside their programme, what the department's manager and
# supervisor do inside their department (owner, 2026-11-13). The world's objects are in theirs.
PROGRAMME = frozenset({R.PROGRAM_MANAGER, R.PROGRAM_SUPERVISOR})
STRUCTURE = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.HR,
        R.HEAD_REGISTRAR,
        R.REGISTRAR,
        R.RESULTS_OFFICER,
        R.ACADEMIC_AFFAIRS,
        R.STUDENT_AFFAIRS,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
COURSES = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.HEAD_REGISTRAR,
        R.ACADEMIC_AFFAIRS,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
ENROLLMENT = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.HEAD_REGISTRAR,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
STUDENTS = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.HEAD_REGISTRAR,
        R.STUDENT_AFFAIRS,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
IMPORTS = frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR})
REPORTS_DEPARTMENT = frozenset(
    {R.SYSTEM_ADMIN, R.ACADEMIC_AFFAIRS, R.DEPARTMENT_MANAGER, R.DEPARTMENT_SUPERVISOR}
    | {R.PROGRAM_MANAGER, R.PROGRAM_SUPERVISOR}  # their programme's report
)
REPORTS_TEACHERS = REPORTS_DEPARTMENT | {R.HR}
RESULTS_VIEW = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.HEAD_REGISTRAR,
        R.RESULTS_OFFICER,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
AUDIT = frozenset({R.SYSTEM_ADMIN, R.DEPARTMENT_MANAGER, R.DEPARTMENT_SUPERVISOR})
# A programme's head and supervisor read the entries filed under their programme.
AUDIT_PROGRAMME = frozenset({R.PROGRAM_MANAGER, R.PROGRAM_SUPERVISOR})
# Roles that read the log of their own field of work (docs/03 §7 ◐; decisions item 8). The
# world's entry ("test", IT) is in nobody's field, so its detail is 404 for them.
AUDIT_DOMAIN = frozenset(
    {R.HEAD_REGISTRAR, R.REGISTRAR, R.RESULTS_OFFICER, R.ACADEMIC_AFFAIRS, R.SITE_MANAGER}
)
# In the world below, the teacher and TA are assigned to IT101 and the student is enrolled.
LEARNING_STAFF = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.ACADEMIC_AFFAIRS,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
        R.TEACHER,
        R.TA,
    }
)
LEARNING = LEARNING_STAFF | {R.STUDENT}
OUTSIDERS = EVERYONE - LEARNING  # learning objects outside your courses are 404
# Course lists and their objects (lectures, assignments, exams, results) are closed to roles that
# neither hold the capability nor teach, assist or study: 403, not an empty list or a 404
# (docs/roles-matrix.md «-»; roles review 2026-11-06). The rest of the course pages still 404.
SHUT = frozenset()
HR_READERS = frozenset({R.SYSTEM_ADMIN, R.HR, R.ACADEMIC_AFFAIRS, R.TEACHER, R.TA})
RESULTS = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.HEAD_REGISTRAR,
        R.RESULTS_OFFICER,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
CORRECTIONS = frozenset({R.SYSTEM_ADMIN, R.RESULTS_OFFICER, R.ACADEMIC_AFFAIRS})
# docs/03 §7 «نتائج: إعدادات العرض»: department roles do not read them (review 2026-10-25 R13).
RESULT_SETTINGS = frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR, R.RESULTS_OFFICER})
CASES = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.STUDENT_AFFAIRS,
        R.HEAD_REGISTRAR,
        R.ACADEMIC_AFFAIRS,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
ONLY_STUDENT = frozenset({R.STUDENT})
INQUIRY_READERS = frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER, R.HEAD_REGISTRAR, R.REGISTRAR})
ADMISSIONS = frozenset(
    {
        R.PROGRAM_MANAGER,
        R.PROGRAM_SUPERVISOR,
        R.SYSTEM_ADMIN,
        R.HEAD_REGISTRAR,
        R.REGISTRAR,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
    }
)
ADMISSION_REVIEW = frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR, R.REGISTRAR})


def _with_supervisor(roles: frozenset) -> frozenset:
    """The system supervisor reads and writes wherever the admin does; only deleting differs
    (owner, 2026-11-05; test_the_system_supervisor_never_deletes)."""
    return roles | {R.SYSTEM_SUPERVISOR} if R.SYSTEM_ADMIN in roles else roles


# url name → (path template, roles allowed to read, roles that get 404 instead of 403)
READS: dict[str, tuple[str, frozenset, frozenset]] = {
    "me": ("/api/v1/me", EVERYONE, frozenset()),
    "me-public-profile": ("/api/v1/me/public-profile", EVERYONE, frozenset()),
    "me-courses": ("/api/v1/me/courses", EVERYONE, frozenset()),
    "system-settings": ("/api/v1/system-settings", frozenset({R.SYSTEM_ADMIN}), frozenset()),
    "system-status": ("/api/v1/system-status", frozenset({R.SYSTEM_ADMIN}), frozenset()),
    "failed-emails": ("/api/v1/failed-emails", frozenset({R.SYSTEM_ADMIN}), frozenset()),
    "backups": ("/api/v1/backups", frozenset({R.SYSTEM_ADMIN}), frozenset()),
    # Requests to delete an announcement or a sent notification (owner, 2026-11-05).
    "deletion-request-list": (
        "/api/v1/deletion-requests",
        frozenset({R.SYSTEM_ADMIN}),
        frozenset(),
    ),
    "college-list": ("/api/v1/colleges", STRUCTURE, frozenset()),
    "college-detail": ("/api/v1/colleges/{college}", STRUCTURE, frozenset()),
    "department-list": ("/api/v1/departments", STRUCTURE, frozenset()),
    "department-detail": ("/api/v1/departments/{dept}", STRUCTURE, frozenset()),
    # What blocks deleting or merging a department: the system admin's structure page only.
    "department-usage": (
        "/api/v1/departments/{dept}/usage",
        frozenset({R.SYSTEM_ADMIN}),
        frozenset(),
    ),
    "program-list": ("/api/v1/programs", STRUCTURE, frozenset()),
    "program-detail": ("/api/v1/programs/{program}", STRUCTURE, frozenset()),
    # The tracks a programme branches into (owner, 2026-12-23).
    "program-track-list": ("/api/v1/program-tracks", STRUCTURE, frozenset()),
    "program-track-detail": ("/api/v1/program-tracks/{track}", STRUCTURE, frozenset()),
    # Who waits for a track, for whoever manages the students (students.manage).
    "track-choices": ("/api/v1/track-choices", ENROLLMENT, frozenset()),
    "academic-year-list": ("/api/v1/academic-years", STRUCTURE, frozenset()),
    "academic-year-detail": ("/api/v1/academic-years/{year}", STRUCTURE, frozenset()),
    "term-list": ("/api/v1/terms", STRUCTURE, frozenset()),
    "term-detail": ("/api/v1/terms/{term}", STRUCTURE, frozenset()),
    "course-list": ("/api/v1/courses", COURSES, frozenset()),
    "course-detail": ("/api/v1/courses/{course}", COURSES, frozenset()),
    "offering-list": ("/api/v1/offerings", COURSES, frozenset()),
    "offering-detail": ("/api/v1/offerings/{offering}", COURSES, frozenset()),
    # Who may be put on a course, for whoever assigns (courses.manage).
    "offering-candidates": (
        "/api/v1/offerings/{offering}/candidates?role=teacher",
        COURSES - {R.HEAD_REGISTRAR},
        frozenset(),
    ),
    "department-members": ("/api/v1/departments/{dept}/members", COURSES, frozenset()),
    # Its head and supervisor, on the department's page (review 2026-11-12).
    "department-leaders": ("/api/v1/departments/{dept}/leaders", COURSES, frozenset()),
    # A programme's head and supervisor (owner, 2026-11-13).
    "program-leaders": ("/api/v1/programs/{program}/leaders", COURSES, frozenset()),
    "enrollment-list": ("/api/v1/enrollments", ENROLLMENT, frozenset()),
    "enrollment-detail": ("/api/v1/enrollments/{enrollment}", ENROLLMENT, frozenset()),
    "student-list": ("/api/v1/students", STUDENTS, frozenset()),
    "student-detail": ("/api/v1/students/{student}", STUDENTS, frozenset()),
    "student-import-list": ("/api/v1/student-imports", IMPORTS, frozenset()),
    # Promotion at the end of a term: preview (GET) and apply (POST, test_promotion).
    "student-promotion": (
        "/api/v1/student-promotion",
        frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR}),
        frozenset(),
    ),
    "student-import-detail": ("/api/v1/student-imports/{batch}", IMPORTS, frozenset()),
    "student-import-rows": ("/api/v1/student-imports/{batch}/rows", IMPORTS, frozenset()),
    "roles": (
        "/api/v1/roles",
        frozenset({R.SYSTEM_ADMIN, R.ACADEMIC_AFFAIRS, R.HEAD_REGISTRAR}),
        frozenset(),
    ),
    "user-list": (
        "/api/v1/users",
        frozenset({R.SYSTEM_ADMIN, R.ACADEMIC_AFFAIRS, R.HEAD_REGISTRAR}),
        frozenset(),
    ),
    # The head registrar sees registrars only, so a teacher is hidden (404).
    # Every holder of users.view reads every account (docs/roles-matrix.md `all`).
    "user-detail": (
        "/api/v1/users/{teacher}",
        frozenset({R.SYSTEM_ADMIN, R.ACADEMIC_AFFAIRS, R.HEAD_REGISTRAR}),
        frozenset(),
    ),
    # The site manager granted only the events manager, folded into it (owner, 2026-12-16).
    "role-assignment-list": (
        "/api/v1/role-assignments",
        frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR, R.ACADEMIC_AFFAIRS}),
        frozenset(),
    ),
    "role-assignment-counts": (
        "/api/v1/role-assignments/counts",
        frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR, R.ACADEMIC_AFFAIRS}),
        frozenset(),
    ),
    "registration-request-list": ("/api/v1/registration-requests", ENROLLMENT, frozenset()),
    "registration-request-detail": (
        "/api/v1/registration-requests/{registration}",
        ENROLLMENT,
        frozenset(),
    ),
    "identity-report-list": ("/api/v1/identity-reports", ENROLLMENT, frozenset()),
    "identity-report-detail": (
        "/api/v1/identity-reports/{identity_report}",
        ENROLLMENT,
        frozenset(),
    ),
    "audit-log-list": ("/api/v1/audit-logs", AUDIT | AUDIT_DOMAIN | AUDIT_PROGRAMME, frozenset()),
    # The world's entry is filed under the department only: not a programme's to read.
    "audit-log-export": (
        "/api/v1/audit-logs/export",
        AUDIT | AUDIT_DOMAIN | AUDIT_PROGRAMME,
        frozenset(),
    ),
    "audit-log-detail": ("/api/v1/audit-logs/{audit}", AUDIT, AUDIT_DOMAIN | AUDIT_PROGRAMME),
    "lecture-list": ("/api/v1/lectures", LEARNING, frozenset()),
    "lecture-detail": ("/api/v1/lectures/{lecture}", LEARNING, SHUT),
    "assignment-list": ("/api/v1/assignments", LEARNING, frozenset()),
    "assignment-detail": ("/api/v1/assignments/{assignment}", LEARNING, SHUT),
    "assignment-submissions": (
        "/api/v1/assignments/{assignment}/submissions",
        LEARNING_STAFF,
        SHUT,  # the enrolled student gets 403 too
    ),
    "assignment-my-submission": (
        "/api/v1/assignments/{assignment}/my-submission",
        frozenset({R.STUDENT}),
        (LEARNING - {R.STUDENT}) | {R.SYSTEM_SUPERVISOR},  # past the gate, not a student
    ),
    "submission-detail": ("/api/v1/submissions/{submission}", LEARNING, OUTSIDERS),
    "file-url": ("/api/v1/files/{file}/url", LEARNING, OUTSIDERS),
    "video-playback": ("/api/v1/videos/{video}/playback", LEARNING, OUTSIDERS),
    # Personal: every user reads their own inbox, preferences and sent list.
    "notification-list": ("/api/v1/notifications", EVERYONE, frozenset()),
    "notification-unread-count": ("/api/v1/notifications/unread-count", EVERYONE, frozenset()),
    "notification-preferences": ("/api/v1/notifications/preferences", EVERYONE, frozenset()),
    "notification-sent-list": ("/api/v1/notifications/sent", EVERYONE, frozenset()),
    "notification-sent-audiences": (
        "/api/v1/notifications/sent/audiences",
        EVERYONE,
        frozenset(),
    ),
    "push-config": ("/api/v1/push/config", EVERYONE, frozenset()),
    "hr-notice-list": ("/api/v1/hr-notices", HR_READERS, frozenset()),
    # Results (the world's teacher teaches IT101, whose result is below)
    "result-import-list": ("/api/v1/result-imports", RESULTS, frozenset()),
    # A results file and its batch belong to a department: a programme head reads the results
    # of their programme, not the department's files (docs/roles-matrix.md, 2026-11-13).
    "result-import-detail": (
        "/api/v1/result-imports/{result_batch}",
        RESULTS - PROGRAMME,
        PROGRAMME,
    ),
    "result-import-rows": (
        "/api/v1/result-imports/{result_batch}/rows",
        RESULTS - PROGRAMME,
        PROGRAMME,
    ),
    "result-list": ("/api/v1/results", RESULTS | {R.TEACHER, R.TA, R.STUDENT}, frozenset()),
    "result-detail": (
        "/api/v1/results/{result}",
        RESULTS | {R.TEACHER},
        frozenset({R.TA, R.STUDENT}),  # past the gate, not theirs
    ),
    "result-export": ("/api/v1/results/export?term={term}", RESULTS | {R.TEACHER}, frozenset()),
    "result-correction-list": ("/api/v1/result-corrections", CORRECTIONS, frozenset()),
    "result-correction-detail": (
        "/api/v1/result-corrections/{correction}",
        CORRECTIONS,
        frozenset(),
    ),
    "result-settings": ("/api/v1/results/settings", RESULT_SETTINGS, frozenset()),
    "grading-scale-list": ("/api/v1/results/grading-scales", RESULT_SETTINGS, frozenset()),
    "term-release-list": ("/api/v1/results/term-releases", RESULT_SETTINGS, frozenset()),
    "me-results": ("/api/v1/me/results", ONLY_STUDENT, EVERYONE - ONLY_STUDENT),
    # Exams (the world's exam is published in IT101; the student has a submitted attempt)
    "exam-list": ("/api/v1/exams", LEARNING, frozenset()),
    "exam-detail": ("/api/v1/exams/{exam}", LEARNING, SHUT),
    "exam-questions": ("/api/v1/exams/{exam}/questions", LEARNING_STAFF, SHUT),
    "exam-problems": ("/api/v1/exams/{exam}/problems", LEARNING_STAFF, SHUT),
    "exam-attempts": ("/api/v1/exams/{exam}/attempts", LEARNING_STAFF, SHUT),
    "exam-stats": ("/api/v1/exams/{exam}/stats", LEARNING_STAFF, SHUT),
    "exam-attempt-detail": ("/api/v1/exam-attempts/{attempt}", LEARNING, OUTSIDERS),
    "exam-attempt-result": (
        "/api/v1/exam-attempts/{attempt}/result",
        ONLY_STUDENT,
        EVERYONE - ONLY_STUDENT,
    ),
    "exam-attempt-clock": (
        "/api/v1/exam-attempts/{attempt}/clock",
        ONLY_STUDENT,
        EVERYONE - ONLY_STUDENT,
    ),
    # Live, content, inquiries
    "live-session-list": ("/api/v1/live-sessions", LEARNING, frozenset()),
    "live-session-detail": ("/api/v1/live-sessions/{live}", LEARNING, SHUT),
    "announcement-list": ("/api/v1/announcements", EVERYONE, frozenset()),
    # Closed to whoever has no inquiries to read: 403, not an empty list (review 2026-12-23).
    "inquiry-list": ("/api/v1/inquiries", INQUIRY_READERS, frozenset()),
    "inquiry-detail": (
        "/api/v1/inquiries/{inquiry}",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset({R.HEAD_REGISTRAR, R.REGISTRAR}),  # a general one is not theirs
    ),
    "page-list": (
        "/api/v1/content/pages",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    "news-list": (
        "/api/v1/content/news",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    "redirect-list": (
        "/api/v1/content/redirects",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    "site-settings": (
        "/api/v1/content/site-settings",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    "menu": (
        "/api/v1/content/menus/header",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    # «الكوادر» in groups (owner, 2026-11-09): the system and the site team.
    "site-staff": ("/api/v1/site-staff", frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}), frozenset()),
    "site-staff-people": (
        "/api/v1/site-staff/people",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    "site-staff-group-list": (
        "/api/v1/site-staff/groups",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    "event-list": (
        "/api/v1/content/events",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    "media-list": (
        "/api/v1/content/media",
        frozenset({R.SYSTEM_ADMIN, R.SITE_MANAGER}),
        frozenset(),
    ),
    # Admissions (the world's application is for an IT program)
    "application-list": ("/api/v1/applications", ADMISSIONS, frozenset()),
    "application-summary": ("/api/v1/applications/summary", ADMISSIONS, frozenset()),
    "application-detail": ("/api/v1/applications/{application}", ADMISSIONS, frozenset()),
    "intake-list": ("/api/v1/intakes", ADMISSIONS, frozenset()),
    "admission-cycle-list": ("/api/v1/admission-cycles", ADMISSIONS, frozenset()),
    "form-template-list": ("/api/v1/form-templates", ADMISSION_REVIEW, frozenset()),
    # Student affairs
    "regulation-list": ("/api/v1/regulations", EVERYONE, frozenset()),
    "regulation-detail": ("/api/v1/regulations/{regulation}", EVERYONE, frozenset()),
    "case-list": ("/api/v1/cases", CASES, frozenset()),
    "case-detail": ("/api/v1/cases/{case}", CASES, frozenset()),
    "my-case-list": ("/api/v1/me/cases", EVERYONE, frozenset()),
    "my-case-detail": ("/api/v1/me/cases/{case}", ONLY_STUDENT, EVERYONE - ONLY_STUDENT),
    "misconduct-report-list": (
        "/api/v1/misconduct-reports",
        CASES | {R.TEACHER, R.TA},
        frozenset(),
    ),
    "misconduct-report-detail": (
        "/api/v1/misconduct-reports/{report}",
        CASES | {R.TEACHER},
        frozenset({R.TA}),  # a TA reads their own reports, not another's
    ),
    "hr-notice-detail": (
        "/api/v1/hr-notices/{hr_notice}",
        frozenset({R.SYSTEM_ADMIN, R.HR, R.ACADEMIC_AFFAIRS, R.TEACHER}),
        frozenset({R.TA}),  # a TA reads notices, not another's
    ),
    # Reports (docs/02 §4.14)
    "report-department": ("/api/v1/reports/department", REPORTS_DEPARTMENT, frozenset()),
    "report-teachers": ("/api/v1/reports/teachers", REPORTS_TEACHERS, frozenset()),
    "report-teacher": (
        "/api/v1/reports/teachers/{teacher}",
        REPORTS_TEACHERS,
        frozenset(),
    ),
    # Department roles read their departments' admissions (docs/03 §7; decisions item 7).
    "report-admissions": (
        "/api/v1/reports/admissions",
        frozenset(
            {
                R.SYSTEM_ADMIN,
                R.HEAD_REGISTRAR,
                R.REGISTRAR,
                R.DEPARTMENT_MANAGER,
                R.DEPARTMENT_SUPERVISOR,
            }
        )
        | PROGRAMME,  # the applications to their programme
        frozenset(),
    ),
    "report-affairs": (
        "/api/v1/reports/affairs",
        frozenset({R.SYSTEM_ADMIN, R.STUDENT_AFFAIRS}),
        frozenset(),
    ),
    # A teacher's or TA's own indicators (docs/03 §7 «👁 ذاته»; decisions item 6).
    "report-my-teaching": (
        "/api/v1/reports/me/teaching",
        frozenset({R.TEACHER, R.TA}),
        frozenset(),
    ),
    "report-snapshot-list": (
        "/api/v1/report-snapshots",
        REPORTS_TEACHERS | {R.HEAD_REGISTRAR, R.REGISTRAR, R.STUDENT_AFFAIRS},
        frozenset(),
    ),
    "transcript": ("/api/v1/transcripts/26-IT-0001", RESULTS_VIEW, frozenset()),
    # Anyone signed in may ask; it only lists courses the user teaches.
    "grading-queue": ("/api/v1/grading-queue", EVERYONE, frozenset()),
    "teacher-directory": (
        "/api/v1/teachers-directory?search=ab",
        frozenset(
            {R.SYSTEM_ADMIN, R.ACADEMIC_AFFAIRS, R.DEPARTMENT_MANAGER, R.DEPARTMENT_SUPERVISOR}
        )
        | PROGRAMME,
        frozenset(),
    ),
    # Course gradebook: its instructors and department learning staff (docs/03 §3.6–3.9)
    "gradebook": (
        "/api/v1/gradebooks/{offering}",
        frozenset(
            {
                R.SYSTEM_ADMIN,
                R.ACADEMIC_AFFAIRS,
                R.DEPARTMENT_MANAGER,
                R.DEPARTMENT_SUPERVISOR,
                R.TEACHER,
                R.TA,
            }
        )
        | PROGRAMME,
        EVERYONE
        - PROGRAMME
        - {
            R.SYSTEM_ADMIN,
            R.ACADEMIC_AFFAIRS,
            R.DEPARTMENT_MANAGER,
            R.DEPARTMENT_SUPERVISOR,
            R.TEACHER,
            R.TA,
        },
    ),
}

# url name → "module::test" that pins down its (write) rules.
_L = "learning.tests.test_learning::"
_F = "files.tests.test_files::"
_N = "notifications.tests.test_notifications::"
_EX = "exams.tests.test_exams::"
_AD = "admissions.tests.test_admissions::"
_PROFILE = "accounts.tests.test_profile::"
_STAFF = "accounts.tests.test_staff_profile::"
_LV = "live.tests.test_live::"
_IQ = "inquiries.tests.test_inquiries::"
_CT = "content.tests.test_content::"
_SS = "content.tests.test_site_staff::"
_RS = "results.tests.test_results::"
_SA = "student_affairs.tests.test_student_affairs::"
_DELETIONS = "content.tests.test_deletion_requests::"
_BACKUP_UPLOAD = "core.tests.test_backups_page::test_only_the_system_admin_uploads_a_backup"
_DELETE_ALL = "core.tests.test_delete_with_everything::test_only_the_system_admin_deletes"
_RECORD_REQUESTS = (
    "content.tests.test_record_deletion_requests::"
    "test_a_head_asks_within_their_scope_and_nothing_changes_until_decided"
)
COVERED_ELSEWHERE = {
    # POST only: a programme's courses from a file, within its writers' scope (2026-12-25).
    "course-import-file": "academic.tests.test_course_import::test_who_may_import",
    # Deciding a deletion request; a sender's own notification (owner, 2026-11-05).
    "deletion-request-approve": _DELETIONS + "test_an_author_asks_and_the_supervisor_approves",
    "deletion-request-reject": _DELETIONS + "test_a_rejected_request_keeps_the_announcement",
    "notification-sent-detail": _DELETIONS
    + "test_a_sent_notification_is_kept_and_deleted_by_request",
    "notification-sent-hide": _DELETIONS
    + "test_a_sender_hides_a_notification_at_once_and_restores_it",
    "notification-sent-restore": _DELETIONS
    + "test_a_sender_hides_a_notification_at_once_and_restores_it",
    # POST only: a department's programmes into another, then it goes (owner, 2026-11-05).
    "department-merge": (
        "organization.tests.test_structure_edit::test_a_department_is_merged_into_another"
    ),
    # «الكوادر» (owner, 2026-10-30): a member's own degrees; academic affairs' review.
    "me-qualifications": _STAFF + "test_staff_degrees_and_photo_on_the_site_with_consent",
    "me-qualification": _STAFF + "test_staff_degrees_and_photo_on_the_site_with_consent",
    "me-links": _STAFF + "test_staff_links_show_on_the_site_only_when_switched_on",
    "me-link": _STAFF + "test_staff_links_show_on_the_site_only_when_switched_on",
    "staff-profiles": _STAFF + "test_staff_degrees_and_photo_on_the_site_with_consent",
    "staff-photo-visibility": _STAFF + "test_staff_degrees_and_photo_on_the_site_with_consent",
    "qualification-visibility": _STAFF + "test_staff_degrees_and_photo_on_the_site_with_consent",
    # A profile photo for an <img> (owner, 2026-10-30): staff photos to anyone signed in, a
    # student's to the staff who may see their record; a redirect, not JSON.
    "photo": _PROFILE + "test_everyone_has_a_photo_cropped_small_and_seen_by_colleagues",
    # A student's own email change (decisions item 13): POST only.
    "me-name": _PROFILE + "test_staff_correct_their_own_name",
    # A student's own semester of the plan (owner, 2026-12-06): POST only.
    "me-semester": "accounts.tests.test_registration_semester::"
    + "test_only_a_student_with_a_record_sets_a_semester",
    # The track a student asks for (owner, 2026-12-23): PUT only.
    "me-track": "tests.permissions.test_programme_tracks::"
    + "test_a_student_asks_for_a_track_when_it_is_time",
    "me-email": _PROFILE + "test_a_student_changes_their_email_with_a_code",
    "me-email-confirm": _PROFILE
    + "test_a_taken_address_gets_no_code_and_a_code_is_for_one_account",
    "application-claim": _AD + "test_claim_and_assign",
    "application-assign": _AD + "test_claim_and_assign",
    "application-transition": _AD + "test_full_journey",
    "application-messages": _AD + "test_claim_and_assign",
    "application-register": _AD + "test_full_journey",
    # The form's college fields (owner, 2026-11-01): reviewers only, release to the applicant.
    "application-staff-answers": "admissions.tests.test_form_rules::"
    + "test_staff_fill_the_college_fields_and_release_some",
    "application-document-link": _AD + "test_full_journey",
    "application-document-review": _AD + "test_full_journey",
    "form-template-detail": _AD + "test_templates_freeze_on_publish",
    "form-template-publish": _AD + "test_templates_freeze_on_publish",
    "form-template-new-version": _AD + "test_templates_freeze_on_publish",
    "intake-detail": _AD + "test_limits_duplicates_and_windows",
    "admission-cycle-detail": _AD + "test_limits_duplicates_and_windows",
    "live-session-join": _LV + "test_link_is_encrypted_hidden_and_timed",
    "live-session-cancel": _LV + "test_bad_links_cancel_and_reminder",
    "inquiry-reply": _IQ + "test_general_inquiry_goes_to_the_site_manager",
    "inquiry-whatsapp": _IQ + "test_general_inquiry_goes_to_the_site_manager",
    "inquiry-transition": _IQ + "test_general_inquiry_goes_to_the_site_manager",
    "inquiry-assign": _IQ + "test_assign_only_to_handlers",
    "inquiry-reroute": _IQ + "test_admission_inquiries_route_to_department_registrars",
    "announcement-detail": _CT + "test_announcement_scopes_and_feed",
    "announcement-publish": _CT + "test_announcement_scopes_and_feed",
    "announcement-archive": _CT + "test_archive_announcement",
    "page-detail": _CT + "test_pages_are_sanitized_and_public_when_published",
    "news-detail": _CT + "test_publishing_asks_for_one_debounced_rebuild",
    "event-detail": _CT + "test_events_media_menus_redirects_settings",
    "media-detail": _CT + "test_events_media_menus_redirects_settings",
    "redirect-detail": _CT + "test_events_media_menus_redirects_settings",
    # Writes only (owner, 2026-11-09).
    "site-staff-group-detail": _SS + "test_groups_are_flexible_but_the_faculty_always_has_one",
    "site-staff-group-order": _SS + "test_groups_reorder_in_one_write",
    "site-staff-entry-list": _SS + "test_the_site_manager_adds_people_and_sorts_them_on_the_matrix",
    "site-staff-entry-detail": _SS
    + "test_the_site_manager_adds_people_and_sorts_them_on_the_matrix",
    "exam-publish": _EX + "test_builder_permissions_and_publishing",
    "exam-close": _EX + "test_close_submits_running_attempts",
    "exam-release": _EX + "test_visibility_modes",
    "exam-question": _EX + "test_builder_permissions_and_publishing",
    "exam-reorder": _EX + "test_reorder_questions",
    "exam-start": _EX + "test_student_takes_the_exam",
    "exam-attempt-answer": _EX + "test_student_takes_the_exam",
    "exam-attempt-submit": _EX + "test_student_takes_the_exam",
    "exam-attempt-signals": _EX + "test_monitor_extend_reopen_invalidate_and_stats",
    "exam-attempt-extend": _EX + "test_monitor_extend_reopen_invalidate_and_stats",
    "exam-attempt-reopen": _EX + "test_monitor_extend_reopen_invalidate_and_stats",
    "exam-attempt-invalidate": _EX + "test_monitor_extend_reopen_invalidate_and_stats",
    "exam-attempt-grade": _EX + "test_student_takes_the_exam",
    "result-import-commit": _RS + "test_import_preview_commit_publish",
    "result-import-publish": _RS + "test_import_preview_commit_publish",
    "result-import-unpublish": _RS + "test_import_preview_commit_publish",
    "result-corrections": _RS + "test_corrections_need_academic_affairs",
    "result-correction-decide": _RS + "test_corrections_need_academic_affairs",
    "grading-scale-detail": _RS + "test_gpa_uses_credit_hours_and_program_scale",
    "term-release-detail": _RS + "test_display_rules",
    "regulation-publish": _SA + "test_regulation_lifecycle",
    "regulation-new-version": _SA + "test_regulation_lifecycle",
    "regulation-acknowledge": _SA + "test_regulation_lifecycle",
    "case-notes": _SA + "test_cases",
    "case-decide": _SA + "test_cases",
    "case-publish": _SA + "test_cases",
    "case-close": _SA + "test_cases",
    "case-reopen": _SA + "test_cases",
    "misconduct-report-resolve": _SA + "test_misconduct_reports",
    "student-status": _SA + "test_student_status",
    "notification-read": _N + "test_inbox_read_and_counts",
    "notification-read-all": _N + "test_inbox_read_and_counts",
    "notification-sent-preview": _N + "test_audience_options_and_preview",
    "push-subscribe": _N + "test_teacher_notifies_their_course_and_push_arrives",
    "push-unsubscribe": _N + "test_push_unsubscribe_and_config",
    "hr-notice-acknowledge": _N + "test_hr_notice",
    "deletion-request-records": _RECORD_REQUESTS,
    "deletion-request-mine": _RECORD_REQUESTS,
    "deletion-preview": _DELETE_ALL,
    "deletions": _DELETE_ALL,
    "deletion-job": _DELETE_ALL,
    "backup-download": "core.tests.test_backups_page::test_only_the_system_admin_downloads",
    "backup-file": "core.tests.test_backups_page::test_only_the_system_admin_downloads",
    "backup-restore": "core.tests.test_backups_page::test_only_the_system_admin_restores",
    "backup-uploads": _BACKUP_UPLOAD,
    "backup-upload": _BACKUP_UPLOAD,
    "backup-upload-restore": _BACKUP_UPLOAD,
    "user-set-active": "accounts.tests.test_accounts::test_set_active",
    "term-set-current": "academic.tests.test_academic::test_set_current_term",
    "report-snapshot-detail": "reports.tests.test_reports::test_snapshots_are_frozen_and_scoped",
    "lecture-publish": _L + "test_students_see_published_lectures_only",
    "lecture-unpublish": _L + "test_resource_removal_and_unpublish",
    "lecture-reorder": _L + "test_lecture_reorder_is_whole_audited_and_for_editors",
    "lecture-mark-viewed": _L + "test_lecture_views_are_counted_for_staff_only",
    "lecture-add-resource": _L + "test_lecture_file_link_is_signed_and_scoped",
    "lecture-remove-resource": _L + "test_resource_removal_and_unpublish",
    "assignment-publish": _L + "test_drafts_are_hidden_and_publish_needs_submission_types",
    "assignment-close": _L + "test_assignment_with_submissions_cannot_be_deleted",
    "assignment-submit": _L + "test_submit_resubmit_and_grade",
    "submission-grade": _L + "test_submit_resubmit_and_grade",
    "submission-approve": _L + "test_rule_grading_is_a_suggestion_until_approved",
    "file-upload": _L + "test_upload_permissions",
    "video-ticket": _F + "test_student_cannot_request_upload_tickets",
    "video-local-upload": _F + "test_local_video_flow",
    "role-assignment-detail": (
        "core.tests.test_permission_matrix::test_revoking_follows_the_same_rules"
    ),
    "auth-login": "accounts.tests.test_auth::test_login_sets_httponly_cookies",
    "auth-refresh": "accounts.tests.test_auth::test_refresh_rotates_and_old_token_dies",
    "auth-logout": "accounts.tests.test_auth::test_logout_revokes_refresh",
    "auth-change-password": "accounts.tests.test_auth::test_a_user_changes_their_own_password",
    "user-reset-password": "accounts.tests.test_auth::test_the_admin_resets_a_users_password",
    "department-member-detail": "academic.tests.test_enrollment::test_members_and_instructors",
    "offering-add-instructor": "academic.tests.test_enrollment::test_members_and_instructors",
    "offering-remove-instructor": "academic.tests.test_enrollment::test_members_and_instructors",
    "offering-ta-grading": "academic.tests.test_ta_grading::test_who_lets_the_tas_grade",
    "offering-ta-announcing": (
        "academic.tests.test_ta_grading::test_who_lets_the_tas_announce_and_what_it_opens"
    ),
    "student-finish": "students.tests.test_finish::test_who_records_that_a_student_finished",
    "enrollment-bulk": "academic.tests.test_enrollment::test_bulk_enroll_is_idempotent",
    "enrollment-drop": "academic.tests.test_enrollment::test_enroll_and_drop",
    "student-import-commit": "students.tests.test_importer::test_preview_then_commit",
    "student-import-reject": "students.tests.test_importer::test_reject_closes_the_batch",
    "registration-request-decide": (
        "accounts.tests.test_registration::test_other_email_waits_for_the_department"
    ),
    "identity-report-decide": (
        "accounts.tests.test_registration::test_a_stolen_record_is_reported_and_freed"
    ),
}


def _url_names() -> set[str]:
    module = importlib.import_module("config.urls_v1")

    def walk(patterns):
        for pattern in patterns:
            if isinstance(pattern, URLResolver):
                yield from walk(pattern.url_patterns)
            else:
                yield pattern.name

    return set(walk(module.urlpatterns))


def test_every_endpoint_has_a_row():
    names = _url_names()
    missing = names - READS.keys() - COVERED_ELSEWHERE.keys()
    assert not missing, f"Add these endpoints to the permission matrix: {sorted(missing)}"
    assert not (READS.keys() | COVERED_ELSEWHERE.keys()) - names, "stale rows"
    for target in COVERED_ELSEWHERE.values():
        module, function = target.split("::")
        assert hasattr(importlib.import_module(module), function), target


@pytest.fixture
def world(users, college, it_dept, it_program, term, it_offering, make_student, make_user):
    student = make_student(it_program, "26-IT-0001")
    enrollment = Enrollment.objects.create(offering=it_offering, student_record=student)
    batch = StudentImportBatch.objects.create(
        file_name="s.csv",
        file=SimpleUploadedFile("s.csv", b"x"),
        uploaded_by=users[R.HEAD_REGISTRAR],
        status=StudentImportBatch.Status.VALIDATED,
    )
    applicant = make_student(it_program, "26-IT-0002")
    applicant.user = User.objects.create_user(
        email="pending@x.test", password="x", full_name_ar="م", is_active=False
    )
    applicant.save()
    registration = RegistrationRequest.objects.create(
        student_record=applicant,
        email="pending@x.test",
        status=RegistrationRequest.Status.PENDING_APPROVAL,
    )
    identity_report = IdentityReport.objects.create(
        student_record=applicant, account=applicant.user, contact_email="real@x.test"
    )
    audit = AuditLog.objects.create(
        action="test", target_type="x", target_id="1", target_repr="x", department=it_dept
    )
    learning = _learning_world(users, it_offering, student)
    return {
        "college": college.pk,
        "dept": it_dept.pk,
        "program": it_program.pk,
        "track": it_program.tracks.create(name_ar="محاسبة").pk,
        "year": term.academic_year_id,
        "term": term.pk,
        "course": it_offering.course_id,
        "offering": it_offering.pk,
        "enrollment": enrollment.pk,
        "student": student.public_id,
        "batch": batch.public_id,
        "teacher": users[R.TEACHER].public_id,
        "registration": registration.public_id,
        "identity_report": identity_report.public_id,
        "audit": audit.pk,
        **learning,
    }


def _learning_world(users, offering, student):
    from datetime import timedelta

    from django.utils import timezone

    from conftest import pdf_upload
    from files.models import StoredFile, VideoAsset
    from learning.models import Assignment, Lecture, LectureResource, Submission

    teacher = users[R.TEACHER]
    offering.instructors.create(user=teacher, role="teacher")
    offering.instructors.create(user=users[R.TA], role="ta")
    student.user = users[R.STUDENT]
    student.save()
    lecture = Lecture.objects.create(
        offering=offering, title_ar="م1", is_published=True, created_by=teacher
    )
    stored = StoredFile.objects.create(
        purpose="lecture",
        offering=offering,
        file=pdf_upload(),
        name="notes.pdf",
        size=10,
        mime="application/pdf",
        sha256="0" * 64,
        uploaded_by=teacher,
    )
    video = VideoAsset.objects.create(
        offering=offering,
        title="v",
        provider="local",
        file=pdf_upload("v.mp4"),
        status="ready",
        uploaded_by=teacher,
    )
    LectureResource.objects.create(lecture=lecture, kind="file", title="f", file=stored)
    LectureResource.objects.create(lecture=lecture, kind="video", title="v", video=video)
    assignment = Assignment.objects.create(
        offering=offering,
        title="w1",
        due_at=timezone.now() + timedelta(days=1),
        submission_types=["text"],
        status="published",
        created_by=teacher,
    )
    submission = Submission.objects.create(
        assignment=assignment, student_record=student, first_submitted_at=timezone.now()
    )
    from notifications.models import HRNotice

    notice = HRNotice.objects.create(teacher=teacher, sent_by=users[R.HR], subject="s", body="b")
    from results.models import AcademicResult, ResultCorrection, ResultImportBatch
    from student_affairs.models import MisconductReport, Regulation, StudentCase

    batch = ResultImportBatch.objects.create(
        file=pdf_upload("r.csv"),
        file_name="r.csv",
        scope="department",
        department=offering.course.department,
        term=offering.term,
        uploaded_by=users[R.RESULTS_OFFICER],
        status="published",
    )
    result = AcademicResult.objects.create(
        student_record=student,
        offering=offering,
        term=offering.term,
        score=80,
        letter="B+",
        grade_points="3.5",
        status="pass",
        is_published=True,
        import_batch=batch,
    )
    correction = ResultCorrection.objects.create(
        result=result, requested_by=users[R.RESULTS_OFFICER], new={"score": "85"}, reason="r"
    )
    regulation = Regulation.objects.create(
        title="r", body="b", status="published", created_by=users[R.STUDENT_AFFAIRS]
    )
    case = StudentCase.objects.create(
        student_record=student,
        kind="conduct",
        title="c",
        published_to_student=True,
        opened_by=users[R.STUDENT_AFFAIRS],
    )
    report = MisconductReport.objects.create(
        offering=offering, student_record=student, reported_by=teacher, evidence="e"
    )
    from exams.models import Exam, ExamAttempt

    exam = Exam.objects.create(
        offering=offering,
        title="e",
        opens_at=timezone.now() - timedelta(hours=1),
        closes_at=timezone.now() + timedelta(hours=1),
        duration_minutes=30,
        status="published",
        created_by=teacher,
    )
    attempt = ExamAttempt.objects.create(
        exam=exam,
        student_record=student,
        started_at=timezone.now(),
        deadline_at=timezone.now() + timedelta(minutes=30),
        submitted_at=timezone.now(),
        status="submitted",
        score=0,
    )
    from contacts.models import Contact
    from inquiries.models import Inquiry
    from live.models import LiveSession

    live = LiveSession(
        scope="offering",
        offering=offering,
        title="l",
        provider="meet",
        starts_at=timezone.now() + timedelta(hours=1),
        ends_at=timezone.now() + timedelta(hours=2),
        host=teacher,
    )
    live.join_url = "https://meet.google.com/abc"
    live.save()
    inquiry = Inquiry.objects.create(
        reference_no="INQ-26-TEST01",
        contact=Contact.objects.create(name="زائر", email="v@x.test"),
        type="general",
        subject="s",
        message="m",
    )
    from admissions.models import AdmissionCycle, Application, ProgramIntake

    cycle = AdmissionCycle.objects.create(
        academic_year=offering.term.academic_year,
        name="c",
        opens_at=timezone.now() - timedelta(days=1),
        closes_at=timezone.now() + timedelta(days=1),
    )
    intake = ProgramIntake.objects.create(cycle=cycle, program=student.program)
    application = Application.objects.create(
        reference_no="APP-2026-000001",
        contact=Contact.objects.create(name="متقدم", email="a@x.test"),
        intake=intake,
        full_name="متقدم",
        status="submitted",
    )
    return {
        "application": application.public_id,
        "live": live.public_id,
        "inquiry": inquiry.public_id,
        "exam": exam.public_id,
        "attempt": attempt.public_id,
        "result_batch": batch.public_id,
        "result": result.pk,
        "correction": correction.public_id,
        "regulation": regulation.public_id,
        "case": case.public_id,
        "report": report.public_id,
        "hr_notice": notice.public_id,
        "lecture": lecture.public_id,
        "assignment": assignment.public_id,
        "submission": submission.public_id,
        "file": stored.public_id,
        "video": video.public_id,
    }


@pytest.mark.parametrize("name", sorted(READS))
def test_read_matrix(name, api, users, world):
    template, allowed, hidden = READS[name]
    allowed = _with_supervisor(allowed)
    url = template.format(**world)
    wrong = []
    anonymous = api().get(url).status_code
    if anonymous != 401:
        wrong.append(f"anonymous: {anonymous} (expected 401)")
    for role in Role:
        expected = 200 if role in allowed else 404 if role in hidden else 403
        got = api(users[role]).get(url).status_code
        if got != expected:
            wrong.append(f"{role.value}: {got} (expected {expected})")
    assert not wrong, f"{name} {url}\n" + "\n".join(wrong)


# ─── Department scope: the same roles, but on another department's objects ──


@pytest.fixture
def other(ba_dept, ba_program, ba_offering, make_student):
    student = make_student(ba_program, "26-BA-0001")
    return {
        "dept": ba_dept,
        "course": ba_offering.course,
        "offering": ba_offering,
        "student": student,
        "enrollment": Enrollment.objects.create(offering=ba_offering, student_record=student),
    }


@pytest.mark.parametrize(
    "role", sorted(r.value for r in (R.DEPARTMENT_MANAGER, R.DEPARTMENT_SUPERVISOR))
)
def test_department_roles_cannot_reach_other_departments(role, api, users, other):
    client = api(users[Role(role)])
    for url in (
        f"/api/v1/courses/{other['course'].pk}",
        f"/api/v1/offerings/{other['offering'].pk}",
        f"/api/v1/students/{other['student'].public_id}",
        f"/api/v1/enrollments/{other['enrollment'].pk}",
    ):
        assert client.get(url).status_code == 404, url
    assert (
        client.patch(f"/api/v1/courses/{other['course'].pk}", {"name_ar": "x"}).status_code == 404
    )
    assert client.get(f"/api/v1/departments/{other['dept'].pk}/members").status_code == 404
    assert client.get(f"/api/v1/departments/{other['dept'].pk}/leaders").status_code == 404
    for url in ("/api/v1/courses", "/api/v1/students", "/api/v1/enrollments"):
        codes = str(client.get(url).data["results"])
        assert "BA101" not in codes and "26-BA-0001" not in codes, url


def test_department_roles_cannot_create_in_other_departments(api, users, ba_program):
    body = {"program": ba_program.pk, "code": "BA900", "name_ar": "مقرر"}
    for role in (R.DEPARTMENT_MANAGER, R.DEPARTMENT_SUPERVISOR):
        assert api(users[role]).post("/api/v1/courses", body).status_code == 403, role


def test_course_moves_into_another_department_are_refused(
    api, users, it_course, ba_dept, ba_program
):
    """A course goes where its programme is: to another department's programme is outside the
    department's scope, and the department alone cannot be changed (owner, 2026-11-13)."""
    client = api(users[R.DEPARTMENT_MANAGER])
    url = f"/api/v1/courses/{it_course.pk}"
    assert client.patch(url, {"program": ba_program.pk}).status_code == 403
    assert client.patch(url, {"department": ba_dept.pk}).status_code == 400
    it_course.refresh_from_db()
    assert it_course.department_id != ba_dept.pk


# ─── Writes ───────────────────────────────────────────────────────────────


def test_course_write_matrix(api, users, it_program):
    writers = {
        R.SYSTEM_ADMIN,
        R.SYSTEM_SUPERVISOR,
        R.ACADEMIC_AFFAIRS,
        R.DEPARTMENT_MANAGER,
        R.DEPARTMENT_SUPERVISOR,
        R.PROGRAM_MANAGER,  # in their programme (the body's)
        R.PROGRAM_SUPERVISOR,
    }
    wrong = []
    for n, role in enumerate(Role):
        body = {"program": it_program.pk, "code": f"IT9{n:02d}", "name_ar": "مقرر"}
        got = api(users[role]).post("/api/v1/courses", body).status_code
        expected = 201 if role in writers else 403
        if got != expected:
            wrong.append(f"{role.value}: {got} (expected {expected})")
    assert not wrong, "\n".join(wrong)


def test_only_managers_delete_courses(api, users, it_course):
    url = f"/api/v1/courses/{it_course.pk}"
    assert api(users[R.DEPARTMENT_SUPERVISOR]).delete(url).status_code == 403
    assert api(users[R.DEPARTMENT_MANAGER]).delete(url).status_code == 204
    assert AuditLog.objects.filter(action="course.delete").exists()


def test_courses_in_use_cannot_be_deleted(api, users, it_offering):
    url = f"/api/v1/courses/{it_offering.course_id}"
    response = api(users[R.DEPARTMENT_MANAGER]).delete(url)
    assert response.status_code == 409
    assert response.data["code"] == "in_use"


@pytest.mark.parametrize("path", ["colleges", "academic-years"])
def test_structure_is_written_by_the_system_admin_only(path, api, users, college):
    body = (
        {"code": "NEW", "name_ar": "كلية"}
        if path == "colleges"
        else {"name": "2027/2028", "starts_on": "2027-09-01", "ends_on": "2028-07-31"}
    )
    for role in Role:
        if role in (R.SYSTEM_ADMIN, R.SYSTEM_SUPERVISOR):
            continue
        assert api(users[role]).post(f"/api/v1/{path}", body).status_code == 403, role
    assert api(users[R.SYSTEM_ADMIN]).post(f"/api/v1/{path}", body).status_code == 201


def test_system_settings_are_admin_only(api, users):
    body = {"student_registration_requires_approval": False}
    assert api(users[R.HEAD_REGISTRAR]).patch("/api/v1/system-settings", body).status_code == 403
    response = api(users[R.SYSTEM_ADMIN]).patch("/api/v1/system-settings", body)
    assert response.status_code == 200
    assert response.data["student_registration_requires_approval"] is False


@pytest.mark.parametrize(
    ("granter", "role", "department", "expected"),
    [
        (R.HEAD_REGISTRAR, R.REGISTRAR, True, 201),
        (R.HEAD_REGISTRAR, R.DEPARTMENT_MANAGER, True, 403),
        (R.ACADEMIC_AFFAIRS, R.DEPARTMENT_MANAGER, True, 201),
        (R.ACADEMIC_AFFAIRS, R.TEACHER, False, 201),
        (R.ACADEMIC_AFFAIRS, R.SYSTEM_ADMIN, False, 403),
        # The site manager granted only the events manager, folded into it (owner, 2026-12-16).
        (R.SITE_MANAGER, R.HR, False, 403),
        (R.DEPARTMENT_MANAGER, R.TEACHER, False, 403),
        (R.SYSTEM_ADMIN, R.HR, False, 201),
        (R.SYSTEM_ADMIN, R.STUDENT, False, 400),
        (R.SYSTEM_ADMIN, R.REGISTRAR, False, 400),  # needs a department
        (R.SYSTEM_ADMIN, R.HR, True, 400),  # college-wide role
    ],
)
def test_who_appoints_whom(api, users, make_user, it_dept, granter, role, department, expected):
    target = make_user()
    body = {"user": str(target.public_id), "role": role.value}
    if department:
        body["department"] = it_dept.pk
    response = api(users[granter]).post("/api/v1/role-assignments", body)
    assert response.status_code == expected, response.data


def test_revoking_follows_the_same_rules(api, users, make_user, it_dept):
    registrar = make_user(R.REGISTRAR, department=it_dept)
    assignment = registrar.role_assignments.get()
    url = f"/api/v1/role-assignments/{assignment.pk}"
    assert api(users[R.ACADEMIC_AFFAIRS]).delete(url).status_code == 404
    assert api(users[R.HEAD_REGISTRAR]).delete(url).status_code == 204
    assert AuditLog.objects.filter(action="role.revoke").exists()


def test_admin_cannot_remove_own_admin_role(api, users):
    admin = users[R.SYSTEM_ADMIN]
    assignment = admin.role_assignments.get()
    response = api(admin).delete(f"/api/v1/role-assignments/{assignment.pk}")
    assert response.status_code == 400


def test_audit_log_is_scoped_and_read_only(api, users, it_dept, ba_dept):
    AuditLog.objects.create(
        action="a", target_type="x", target_id="1", target_repr="it", department=it_dept
    )
    AuditLog.objects.create(
        action="b", target_type="x", target_id="2", target_repr="ba", department=ba_dept
    )
    AuditLog.objects.create(action="c", target_type="x", target_id="3", target_repr="college")
    manager_sees = {
        row["target_repr"]
        for row in api(users[R.DEPARTMENT_MANAGER]).get("/api/v1/audit-logs").data["results"]
    }
    assert "it" in manager_sees and not {"ba", "college"} & manager_sees
    admin_sees = {
        row["target_repr"]
        for row in api(users[R.SYSTEM_ADMIN]).get("/api/v1/audit-logs").data["results"]
    }
    assert {"it", "ba", "college"} <= admin_sees
    entry = AuditLog.objects.get(action="a")
    for method in ("put", "patch", "delete"):
        response = getattr(api(users[R.SYSTEM_ADMIN]), method)(f"/api/v1/audit-logs/{entry.pk}")
        assert response.status_code == 405, method


# Write gates for endpoints whose READS row says nothing about writing (review 2026-10-04
# B7). An empty body is enough: a role without the write capability is refused (403) before
# validation; a writer gets past the gate (400 for the empty body, never 403).
WRITE_GATES: dict[str, tuple[str, frozenset]] = {
    "backups": ("/api/v1/backups", frozenset({R.SYSTEM_ADMIN})),
    "admission cycles": ("/api/v1/admission-cycles", frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR})),
    "intakes": ("/api/v1/intakes", frozenset({R.SYSTEM_ADMIN, R.HEAD_REGISTRAR})),
    "grading scales": (
        "/api/v1/results/grading-scales",
        frozenset({R.SYSTEM_ADMIN, R.RESULTS_OFFICER}),
    ),
}


@pytest.mark.parametrize("name", sorted(WRITE_GATES))
def test_write_gate(name, api, users):
    path, writers = WRITE_GATES[name]
    writers = _with_supervisor(writers)
    wrong = []
    for role in Role:
        got = api(users[role]).post(path, {}, format="json").status_code
        allowed = got != 403
        if allowed != (role in writers):
            wrong.append(f"{role.value}: {got}")
    assert not wrong, f"{name}: " + ", ".join(wrong)
