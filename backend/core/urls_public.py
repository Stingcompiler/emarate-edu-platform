from django.urls import path

from accounts import views as accounts
from admissions import views as admissions
from content import staff_views as site_staff
from content import views as content
from files import views as files
from inquiries import views as inquiries
from organization import public as catalogue
from student_affairs import public as regulations

from . import views

urlpatterns = [
    path("health", views.health, name="health"),
    path("health/all", views.health_all, name="health-all"),
    path("maintenance", views.maintenance, name="maintenance"),
    path("csrf", accounts.CsrfView.as_view(), name="csrf"),
    path("registration/start", accounts.RegistrationStartView.as_view(), name="registration-start"),
    path(
        "registration/programs",
        accounts.RegistrationProgramsView.as_view(),
        name="registration-programs",
    ),
    path(
        "registration/options",
        accounts.RegistrationOptionsView.as_view(),
        name="registration-options",
    ),
    path(
        "registration/verify", accounts.RegistrationVerifyView.as_view(), name="registration-verify"
    ),
    path(
        "registration/complete",
        accounts.RegistrationCompleteView.as_view(),
        name="registration-complete",
    ),
    path(
        "registration/report", accounts.RegistrationReportView.as_view(), name="registration-report"
    ),
    path("password/forgot", accounts.PasswordForgotView.as_view(), name="password-forgot"),
    path("password/reset", accounts.PasswordResetView.as_view(), name="password-reset"),
    path("activate", accounts.ActivateView.as_view(), name="activate"),
    path("files/<str:token>", files.FileDownloadView.as_view(), name="file-download"),
    path("inquiries", inquiries.PublicInquiryView.as_view(), name="public-inquiry"),
    path("site", content.PublicSiteSettingsView.as_view(), name="public-site"),
    path(
        "portal-icon/<str:kind>.png",
        content.PublicPortalIconView.as_view(),
        name="public-portal-icon",
    ),
    path(
        "portal-icon/<str:kind>.webp",
        content.PublicPortalIconView.as_view(),
        {"ext": "webp"},
        name="public-portal-icon-webp",
    ),
    path(
        "staff-photos/<uuid:public_id>.webp",
        catalogue.PublicStaffPhotoView.as_view(),
        name="public-staff-photo",
    ),
    path("intakes", admissions.PublicIntakesView.as_view(), name="public-intakes"),
    path("intakes/<int:pk>", admissions.PublicIntakeView.as_view(), name="public-intake"),
    path("visitor/otp", admissions.VisitorOTPView.as_view(), name="visitor-otp"),
    path("visitor/verify", admissions.VisitorVerifyView.as_view(), name="visitor-verify"),
    path(
        "applications/<str:reference_no>",
        admissions.PublicApplicationStatusView.as_view(),
        name="public-application-status",
    ),
    path("pages", catalogue.PublicPagesView.as_view(), name="public-pages"),
    path("pages/<path:slug>", content.PublicPageView.as_view(), name="public-page"),
    path("departments", catalogue.PublicDepartmentsView.as_view(), name="public-departments"),
    path(
        "departments/<str:code>",
        catalogue.PublicDepartmentView.as_view(),
        name="public-department",
    ),
    path("programs", catalogue.PublicProgramsView.as_view(), name="public-programs"),
    path("staff", site_staff.PublicStaffView.as_view(), name="public-staff"),
    path("programs/<str:code>", catalogue.PublicProgramView.as_view(), name="public-program"),
    path("stats", catalogue.PublicStatsView.as_view(), name="public-stats"),
    path("news", content.PublicNewsList.as_view(), name="public-news"),
    path("news/<str:slug>", content.PublicNewsDetail.as_view(), name="public-news-detail"),
    path("events", content.PublicEventList.as_view(), name="public-events"),
    path("events/<str:slug>", content.PublicEventDetail.as_view(), name="public-event-detail"),
    path("announcements", content.PublicAnnouncementList.as_view(), name="public-announcements"),
    path("regulations", regulations.PublicRegulationsView.as_view(), name="public-regulations"),
    path(
        "regulations/<uuid:public_id>/file",
        regulations.PublicRegulationFileView.as_view(),
        name="public-regulation-file",
    ),
    path("calendar", catalogue.PublicCalendarView.as_view(), name="public-calendar"),
    path("menus/<slug:key>", content.PublicMenuView.as_view(), name="public-menu"),
    path("redirects", content.PublicRedirectView.as_view(), name="public-redirect"),
    path(
        "inquiries/<str:reference_no>",
        inquiries.PublicInquiryStatusView.as_view(),
        name="public-inquiry-status",
    ),
    path(
        "webhooks/bunny-stream",
        files.BunnyStreamWebhookView.as_view(),
        name="bunny-stream-webhook",
    ),
]
