"""Authenticated portal API — /api/v1/ (docs/05 §7)."""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from academic import views as academic
from accounts import views as accounts
from admissions import views as admissions
from audit import views as audit
from content import staff_views as site_staff
from content import views as content
from core import deletion_views
from exams import views as exams
from files import views as files
from inquiries import views as inquiries
from learning import views as learning
from live import views as live
from notifications import views as notifications
from organization import backups as backup_views
from organization import views as organization
from reports import views as reports
from results import views as results
from student_affairs import views as student_affairs
from students import views as students

router = SimpleRouter(trailing_slash=False)
router.register("colleges", organization.CollegeViewSet, basename="college")
router.register("departments", organization.DepartmentViewSet, basename="department")
router.register("programs", organization.ProgramViewSet, basename="program")
router.register("program-tracks", organization.ProgramTrackViewSet, basename="program-track")
router.register("academic-years", academic.AcademicYearViewSet, basename="academic-year")
router.register("terms", academic.TermViewSet, basename="term")
router.register("courses", academic.CourseViewSet, basename="course")
router.register("offerings", academic.OfferingViewSet, basename="offering")
router.register("enrollments", academic.EnrollmentViewSet, basename="enrollment")
router.register("students", students.StudentRecordViewSet, basename="student")
router.register("student-imports", students.StudentImportViewSet, basename="student-import")
router.register("users", accounts.UserViewSet, basename="user")
router.register("role-assignments", accounts.RoleAssignmentViewSet, basename="role-assignment")
router.register(
    "registration-requests", accounts.RegistrationRequestViewSet, basename="registration-request"
)
router.register("identity-reports", accounts.IdentityReportViewSet, basename="identity-report")
router.register("audit-logs", audit.AuditLogViewSet, basename="audit-log")
router.register("lectures", learning.LectureViewSet, basename="lecture")
router.register("assignments", learning.AssignmentViewSet, basename="assignment")
router.register("submissions", learning.SubmissionViewSet, basename="submission")
router.register("notifications/sent", notifications.SentViewSet, basename="notification-sent")
router.register("notifications", notifications.InboxViewSet, basename="notification")
router.register("hr-notices", notifications.HRNoticeViewSet, basename="hr-notice")
router.register("result-imports", results.ResultImportViewSet, basename="result-import")
router.register("result-corrections", results.CorrectionViewSet, basename="result-correction")
router.register("results/grading-scales", results.GradingScaleViewSet, basename="grading-scale")
router.register("results/term-releases", results.TermReleaseViewSet, basename="term-release")
router.register("results", results.ResultViewSet, basename="result")
router.register("exams", exams.ExamViewSet, basename="exam")
router.register("exam-attempts", exams.AttemptViewSet, basename="exam-attempt")
router.register("live-sessions", live.LiveSessionViewSet, basename="live-session")
router.register("inquiries", inquiries.InquiryViewSet, basename="inquiry")
router.register("announcements", content.AnnouncementViewSet, basename="announcement")
router.register("deletion-requests", content.DeletionRequestViewSet, basename="deletion-request")
router.register("admission-cycles", admissions.CycleViewSet, basename="admission-cycle")
router.register("intakes", admissions.IntakeViewSet, basename="intake")
router.register("form-templates", admissions.TemplateViewSet, basename="form-template")
router.register("applications", admissions.ApplicationViewSet, basename="application")
router.register("report-snapshots", reports.ReportSnapshotViewSet, basename="report-snapshot")
router.register("content/pages", content.PageViewSet, basename="page")
router.register("content/news", content.NewsViewSet, basename="news")
router.register("content/events", content.EventViewSet, basename="event")
router.register("content/media", content.MediaAssetViewSet, basename="media")
router.register("content/redirects", content.RedirectViewSet, basename="redirect")
router.register("regulations", student_affairs.RegulationViewSet, basename="regulation")
router.register("cases", student_affairs.CaseViewSet, basename="case")
router.register("me/cases", student_affairs.MyCasesViewSet, basename="my-case")
router.register(
    "misconduct-reports", student_affairs.MisconductReportViewSet, basename="misconduct-report"
)

urlpatterns = [
    path("auth/login", accounts.LoginView.as_view(), name="auth-login"),
    path("auth/refresh", accounts.RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout", accounts.LogoutView.as_view(), name="auth-logout"),
    path(
        "auth/change-password", accounts.ChangePasswordView.as_view(), name="auth-change-password"
    ),
    path("me", accounts.MeView.as_view(), name="me"),
    path("student-promotion", students.StudentPromotionView.as_view(), name="student-promotion"),
    path("me/name", accounts.MyNameView.as_view(), name="me-name"),
    path("me/track", students.MyTrackView.as_view(), name="me-track"),
    path("track-choices", students.TrackChoicesView.as_view(), name="track-choices"),
    path("me/semester", accounts.MySemesterView.as_view(), name="me-semester"),
    path("me/email", accounts.MyEmailView.as_view(), name="me-email"),
    path("me/email/confirm", accounts.MyEmailConfirmView.as_view(), name="me-email-confirm"),
    path("me/public-profile", accounts.MyPublicProfileView.as_view(), name="me-public-profile"),
    path("me/qualifications", accounts.MyQualificationsView.as_view(), name="me-qualifications"),
    path(
        "me/qualifications/<int:pk>",
        accounts.MyQualificationView.as_view(),
        name="me-qualification",
    ),
    path("me/links", accounts.MyLinksView.as_view(), name="me-links"),
    path("me/links/<int:pk>", accounts.MyLinkView.as_view(), name="me-link"),
    path("staff-profiles", accounts.StaffProfilesView.as_view(), name="staff-profiles"),
    path(
        "staff-profiles/<uuid:public_id>/photo",
        accounts.StaffPhotoVisibilityView.as_view(),
        name="staff-photo-visibility",
    ),
    path(
        "qualifications/<int:pk>/visibility",
        accounts.QualificationVisibilityView.as_view(),
        name="qualification-visibility",
    ),
    path("roles", accounts.RolesView.as_view(), name="roles"),
    path("me/courses", academic.MyCoursesView.as_view(), name="me-courses"),
    path("system-settings", organization.SystemSettingsView.as_view(), name="system-settings"),
    path("failed-emails", notifications.FailedMailView.as_view(), name="failed-emails"),
    path("system-status", organization.SystemStatusView.as_view(), name="system-status"),
    path("backups", backup_views.BackupsView.as_view(), name="backups"),
    path("backups/download", backup_views.BackupDownloadView.as_view(), name="backup-download"),
    path("backups/file/<str:ticket>", backup_views.BackupFileView.as_view(), name="backup-file"),
    path("backups/restore", backup_views.BackupRestoreView.as_view(), name="backup-restore"),
    path("backups/uploads", backup_views.BackupUploadsView.as_view(), name="backup-uploads"),
    path(
        "backups/uploads/<str:upload_id>",
        backup_views.BackupUploadView.as_view(),
        name="backup-upload",
    ),
    path(
        "backups/uploads/<str:upload_id>/restore",
        backup_views.BackupUploadRestoreView.as_view(),
        name="backup-upload-restore",
    ),
    path(
        "departments/<int:department_id>/members",
        academic.DepartmentMembersView.as_view(),
        name="department-members",
    ),
    path(
        "departments/<int:department_id>/leaders",
        academic.DepartmentLeadersView.as_view(),
        name="department-leaders",
    ),
    path(
        "programs/<int:program_id>/leaders",
        academic.ProgramLeadersView.as_view(),
        name="program-leaders",
    ),
    path(
        "departments/<int:department_id>/members/<int:membership_id>",
        academic.DepartmentMemberDetailView.as_view(),
        name="department-member-detail",
    ),
    path("files", files.FileUploadView.as_view(), name="file-upload"),
    path("files/<uuid:public_id>/url", files.FileUrlView.as_view(), name="file-url"),
    path("photos/<uuid:public_id>", files.PhotoView.as_view(), name="photo"),
    path("videos/upload-ticket", files.VideoTicketView.as_view(), name="video-ticket"),
    path(
        "videos/<uuid:public_id>/upload",
        files.VideoLocalUploadView.as_view(),
        name="video-local-upload",
    ),
    path(
        "videos/<uuid:public_id>/playback", files.VideoPlaybackView.as_view(), name="video-playback"
    ),
    path(
        "notifications/preferences",
        notifications.PreferencesView.as_view(),
        name="notification-preferences",
    ),
    path("push/config", notifications.PushConfigView.as_view(), name="push-config"),
    path("push/subscriptions", notifications.PushSubscriptionView.as_view(), name="push-subscribe"),
    path(
        "push/subscriptions/remove",
        notifications.PushUnsubscribeView.as_view(),
        name="push-unsubscribe",
    ),
    path("me/results", results.MyResultsView.as_view(), name="me-results"),
    path(
        "deletions/preview", deletion_views.DeletionPreviewView.as_view(), name="deletion-preview"
    ),
    path("deletions", deletion_views.DeletionView.as_view(), name="deletions"),
    path(
        "deletions/jobs/<str:job_id>", deletion_views.DeletionJobView.as_view(), name="deletion-job"
    ),
    path("gradebooks/<int:offering_id>", learning.GradebookView.as_view(), name="gradebook"),
    path("grading-queue", learning.GradingQueueView.as_view(), name="grading-queue"),
    path("teachers-directory", academic.TeacherDirectoryView.as_view(), name="teacher-directory"),
    path("reports/department", reports.DepartmentReportView.as_view(), name="report-department"),
    path("reports/teachers", reports.TeachersReportView.as_view(), name="report-teachers"),
    path("reports/me/teaching", reports.MyTeachingView.as_view(), name="report-my-teaching"),
    path(
        "reports/teachers/<uuid:public_id>",
        reports.TeacherProfileView.as_view(),
        name="report-teacher",
    ),
    path("reports/admissions", reports.AdmissionsReportView.as_view(), name="report-admissions"),
    path("reports/affairs", reports.AffairsReportView.as_view(), name="report-affairs"),
    path(
        "transcripts/<str:university_number>",
        reports.TranscriptView.as_view(),
        name="transcript",
    ),
    path("results/settings", results.DisplaySettingsView.as_view(), name="result-settings"),
    path(
        "students/<uuid:public_id>/status",
        student_affairs.StudentStatusView.as_view(),
        name="student-status",
    ),
    path("content/site-settings", content.SiteSettingsView.as_view(), name="site-settings"),
    path("content/menus/<slug:key>", content.MenuView.as_view(), name="menu"),
    # «الكوادر» in groups (owner, 2026-11-09).
    path("site-staff", site_staff.StaffBoardView.as_view(), name="site-staff"),
    path("site-staff/people", site_staff.StaffPeopleView.as_view(), name="site-staff-people"),
    path("site-staff/groups", site_staff.StaffGroupsView.as_view(), name="site-staff-group-list"),
    path(
        "site-staff/groups/order",
        site_staff.StaffGroupOrderView.as_view(),
        name="site-staff-group-order",
    ),
    path(
        "site-staff/groups/<int:pk>",
        site_staff.StaffGroupView.as_view(),
        name="site-staff-group-detail",
    ),
    path("site-staff/entries", site_staff.StaffEntriesView.as_view(), name="site-staff-entry-list"),
    path(
        "site-staff/entries/<uuid:public_id>",
        site_staff.StaffEntryView.as_view(),
        name="site-staff-entry-detail",
    ),
    path("", include(router.urls)),
]
