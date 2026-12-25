"""Account endpoints: auth (cookies), /me, public registration, users and roles."""

import contextlib
import time

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.utils.translation import gettext
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotAuthenticated, NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenBackendError, TokenError
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.tokens import RefreshToken

from audit.services import RequestMeta, record, snapshot
from core.errors import Invalid
from core.permissions import capability
from core.throttles import PublicReadThrottle
from organization.models import SystemSettings
from students import placement
from students.models import StudentRecord

from . import profile, rbac, services, staff_profile
from .models import IdentityReport, RegistrationRequest, RoleAssignment, User
from .rbac import Role
from .serializers import (
    ActivateSerializer,
    ChangePasswordSerializer,
    DetailSerializer,
    EmailChangeSerializer,
    EmailConfirmSerializer,
    HiddenSerializer,
    IdentityDecisionSerializer,
    IdentityReportCreateSerializer,
    IdentityReportSerializer,
    LoginSerializer,
    MeSerializer,
    MyContactSerializer,
    MySemesterSerializer,
    PasswordForgotSerializer,
    PasswordResetSerializer,
    PublicProfileSerializer,
    QualificationSerializer,
    RegistrationCompleteResponseSerializer,
    RegistrationCompleteSerializer,
    RegistrationDecisionSerializer,
    RegistrationOptionsSerializer,
    RegistrationRequestSerializer,
    RegistrationStartResponseSerializer,
    RegistrationStartWithSemesterSerializer,
    RegistrationVerifySerializer,
    RoleAssignmentDetailSerializer,
    RoleGrantSerializer,
    StaffLinkSerializer,
    StaffProfileSerializer,
    TemporaryPasswordSerializer,
    UserActiveSerializer,
    UserCreateSerializer,
    UserNameSerializer,
    UserProfileAdminSerializer,
    UserSerializer,
)
from .throttles import (
    IdentityReportThrottle,
    LoginThrottle,
    OTPIPThrottle,
    OTPTargetThrottle,
    PasswordCheckThrottle,
    RegistrationMissThrottle,
    SessionThrottle,
)

REFRESH_COOKIE_PATH = "/api/v1/auth/"


def _set_auth_cookies(response: Response, refresh: RefreshToken) -> None:
    jwt = settings.SIMPLE_JWT
    common = {
        "httponly": True,
        "secure": settings.AUTH_COOKIE_SECURE,
        "samesite": settings.AUTH_COOKIE_SAMESITE,
    }
    response.set_cookie(
        settings.AUTH_COOKIE_ACCESS,
        str(refresh.access_token),
        max_age=int(jwt["ACCESS_TOKEN_LIFETIME"].total_seconds()),
        path="/",
        **common,
    )
    response.set_cookie(
        settings.AUTH_COOKIE_REFRESH,
        str(refresh),
        max_age=int(jwt["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=REFRESH_COOKIE_PATH,  # only ever sent to the auth endpoints
        **common,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(settings.AUTH_COOKIE_ACCESS, path="/")
    response.delete_cookie(settings.AUTH_COOKIE_REFRESH, path=REFRESH_COOKIE_PATH)


# ─── Auth ─────────────────────────────────────────────────────────────────


@method_decorator(ensure_csrf_cookie, name="get")
class CsrfView(APIView):
    """Sets the ``csrftoken`` cookie; the portal calls it once before logging in."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [SessionThrottle]

    @extend_schema(responses=DetailSerializer, tags=["auth"])
    def get(self, request):
        return Response({"detail": gettext("ok")})


class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginThrottle]

    @extend_schema(request=LoginSerializer, responses={200: MeSerializer}, tags=["auth"])
    def post(self, request):
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = services.login(data.validated_data["identifier"], data.validated_data["password"])
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        # The session comes with the CSRF cookie its writes need: CsrfView sets it before, but a
        # crowded network can be refused there, and the student then could not start an exam.
        get_token(request)
        response = Response(MeSerializer(user).data)
        _set_auth_cookies(response, services.issue_tokens(user))
        return response


class RefreshView(APIView):
    """Rotates the refresh token (the old one is blacklisted) and renews both cookies."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [SessionThrottle]

    @extend_schema(request=None, responses={200: DetailSerializer}, tags=["auth"])
    def post(self, request):
        raw = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH)
        if not raw:
            raise NotAuthenticated(gettext("No session."))
        try:
            old = RefreshToken(raw)
            user = User.objects.get(pk=old["user_id"], is_active=True)
            if not services.token_is_current(old, user):
                raise TokenError("revoked")  # signed out everywhere, or restored, since
            old.blacklist()
            cache.set(_ROTATED.format(old["jti"]), (user.pk, time.time()), REFRESH_REUSE_GRACE)
        except (TokenError, User.DoesNotExist):
            user = _just_rotated(raw)
            if user is None:
                response = Response(
                    {"detail": gettext("Session expired.")}, status=status.HTTP_401_UNAUTHORIZED
                )
                _clear_auth_cookies(response)
                return response
        response = Response({"detail": gettext("ok")})
        _set_auth_cookies(response, services.issue_tokens(user))
        return response


# Two tabs (or the browser and the installed app) share the cookies and can refresh at the
# same moment with the same token: the first rotates it, the second arrives with a token that
# was just blacklisted. Accept a token *rotated* (not logged out) in the last few seconds
# instead of signing every tab out. Logout never marks tokens, so it stays final.
REFRESH_REUSE_GRACE = 30  # seconds
_ROTATED = "auth:rotated:{}"


def _just_rotated(raw: str) -> User | None:
    """The user of a genuine, unexpired refresh token rotated within the grace period."""
    try:
        payload = token_backend.decode(raw, verify=True)  # signature and expiry, not blacklist
    except TokenBackendError:
        return None
    if payload.get("token_type") != "refresh":
        return None
    rotated = cache.get(_ROTATED.format(payload.get("jti")))
    if rotated is None:
        return None
    user_id, rotated_at = rotated if isinstance(rotated, tuple) else (rotated, 0.0)
    if str(user_id) != str(payload.get("user_id")):
        return None
    # Signed out or password changed after this rotation: the grace is over.
    cut = cache.get(services.REFRESH_CUT.format(user_id))
    if cut is not None and cut >= rotated_at:
        return None
    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is None or not services.token_is_current(payload, user):
        return None
    return user


class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(request=None, responses={200: DetailSerializer}, tags=["auth"])
    def post(self, request):
        raw = request.COOKIES.get(settings.AUTH_COOKIE_REFRESH)
        if raw:
            with contextlib.suppress(TokenError):
                RefreshToken(raw).blacklist()
            with contextlib.suppress(TokenBackendError):
                user_id = token_backend.decode(raw, verify=True).get("user_id")
                if user_id is not None:
                    services.end_refresh_grace(user_id)
        response = Response({"detail": gettext("ok")})
        _clear_auth_cookies(response)
        return response


class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses=MeSerializer, tags=["me"])
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=MyContactSerializer, responses=MeSerializer, tags=["me"])
    def patch(self, request):
        """A student's phone and photo (decisions item 13)."""
        data = MyContactSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        user = profile.update_contact(
            RequestMeta.from_request(request), request.user, **data.validated_data
        )
        return Response(MeSerializer(user).data)


class MySemesterView(APIView):
    """A student's own semester of the plan (owner, 2026-12-06): set once when asked at
    sign-in; changed later only while the system admin allows it, once a term."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=MySemesterSerializer, responses=MeSerializer, tags=["me"])
    def post(self, request):
        data = MySemesterSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        record_ = StudentRecord.objects.filter(user=request.user).first()
        placement.choose(
            RequestMeta.from_request(request), record_, data.validated_data["semester"]
        )
        return Response(MeSerializer(User.objects.get(pk=request.user.pk)).data)


class MyNameView(APIView):
    """Staff correct their own name; a student's is the registrar's (owner, 2026-11-08)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=UserNameSerializer, responses=MeSerializer, tags=["me"])
    def patch(self, request):
        data = UserNameSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = profile.rename_self(
            RequestMeta.from_request(request), request.user, **data.validated_data
        )
        return Response(MeSerializer(user).data)


class MyEmailView(APIView):
    """Step 1: a code to the new address (the same answer whether or not it is taken)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [OTPIPThrottle, OTPTargetThrottle]

    @extend_schema(request=EmailChangeSerializer, responses={202: None}, tags=["me"])
    def post(self, request):
        data = EmailChangeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        profile.start_email_change(
            RequestMeta.from_request(request), request.user, data.validated_data["email"]
        )
        return Response(status=status.HTTP_202_ACCEPTED)


class MyEmailConfirmView(APIView):
    """Step 2: the code makes the new address the account's email."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=EmailConfirmSerializer, responses=MeSerializer, tags=["me"])
    def post(self, request):
        data = EmailConfirmSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = profile.confirm_email_change(
            RequestMeta.from_request(request),
            request.user,
            data.validated_data["email"],
            data.validated_data["code"],
        )
        return Response(MeSerializer(user).data)


class RoleSummarySerializer(serializers.Serializer):
    key = serializers.CharField()
    label = serializers.CharField()
    department_scoped = serializers.BooleanField()
    program_scoped = serializers.BooleanField()
    users = serializers.IntegerField()


class CapabilityRowSerializer(serializers.Serializer):
    key = serializers.CharField()
    roles = serializers.ListField(child=serializers.CharField())


class RolesMatrixSerializer(serializers.Serializer):
    roles = RoleSummarySerializer(many=True)
    capabilities = CapabilityRowSerializer(many=True)


class RolesView(APIView):
    """«الأدوار والصلاحيات», read-only (review 2026-09-29 PR 7, board DesktopRolesMatrix): the
    roles, how many active accounts hold each, and which roles carry each capability — read from
    accounts/rbac.py, the one source of truth (docs/03). Changing them is a code change."""

    permission_classes = [IsAuthenticated, capability("users.view")]

    @extend_schema(responses=RolesMatrixSerializer, tags=["users"])
    def get(self, request):
        counts = dict(
            RoleAssignment.objects.filter(user__is_active=True)
            .values("role")
            .annotate(n=Count("user", distinct=True))
            .order_by()
            .values_list("role", "n")
        )
        roles = [
            {
                "key": role.value,
                "label": role.label,
                "department_scoped": role in rbac.DEPARTMENT_SCOPED_ROLES,
                "program_scoped": role in rbac.PROGRAM_SCOPED_ROLES,
                "users": counts.get(role.value, 0),
            }
            for role in Role
        ]
        capabilities = [
            {"key": key, "roles": sorted(str(r) for r in allowed)}
            for key, allowed in rbac.CAPABILITIES.items()
        ]
        return Response({"roles": roles, "capabilities": capabilities})


class MyPublicProfileView(APIView):
    """The member's own choice to appear on their department's public page, and how
    (owner decision 2026-09-30). Only the member sets it; the change is audited."""

    permission_classes = [IsAuthenticated]
    FIELDS = [
        "public_profile",
        "full_name_en",
        "academic_title_ar",
        "academic_title_en",
        "public_photo",
        "research_interests",
    ]

    @extend_schema(responses=PublicProfileSerializer, tags=["me"])
    def get(self, request):
        return Response(PublicProfileSerializer(request.user).data)

    @extend_schema(request=PublicProfileSerializer, responses=PublicProfileSerializer, tags=["me"])
    def patch(self, request):
        serializer = PublicProfileSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        # Leaving the site is anyone's own right; appearing on it is the staff's.
        leaving = serializer.validated_data == {"public_profile": False}
        if not leaving and not staff_profile.on_staff(request.user):
            raise PermissionDenied(gettext("Only staff appear on the public pages."))
        old = snapshot(request.user, self.FIELDS)
        with transaction.atomic():
            # Only the fields sent: a full-row save of the request's user wrote back a photo
            # academic affairs had just hidden (review 2026-11 I4).
            user = request.user
            for field, value in serializer.validated_data.items():
                setattr(user, field, value)
            user.save(update_fields=list(serializer.validated_data))
            record(
                RequestMeta.from_request(request),
                "profile.public_update",
                user,
                old=old,
                new=snapshot(user, self.FIELDS),
            )
            # The department pages show these: rebuild the site (owner, 2026-10-30).
            staff_profile.site_changed()
        return Response(PublicProfileSerializer(user).data)


class MyQualificationsView(APIView):
    """The member's own degrees, shown on the site's «الكوادر» (owner, 2026-10-30)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=QualificationSerializer(many=True), tags=["me"])
    def get(self, request):
        return Response(
            QualificationSerializer(
                staff_profile.ranked(request.user.qualifications.all()), many=True
            ).data
        )

    @extend_schema(request=QualificationSerializer, responses=QualificationSerializer, tags=["me"])
    def post(self, request):
        data = QualificationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        q = staff_profile.add(
            RequestMeta.from_request(request), request.user, **data.validated_data
        )
        return Response(QualificationSerializer(q).data, status=201)


class MyQualificationView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=QualificationSerializer, responses=QualificationSerializer, tags=["me"])
    def patch(self, request, pk):
        data = QualificationSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        q = staff_profile.change(
            RequestMeta.from_request(request), request.user, pk, **data.validated_data
        )
        return Response(QualificationSerializer(q).data)

    @extend_schema(responses={204: None}, tags=["me"])
    def delete(self, request, pk):
        staff_profile.remove(RequestMeta.from_request(request), request.user, pk)
        return Response(status=204)


class MyLinksView(APIView):
    """The member's accounts elsewhere; each shows on the site only when switched on."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=StaffLinkSerializer(many=True), tags=["me"])
    def get(self, request):
        return Response(StaffLinkSerializer(request.user.staff_links.all(), many=True).data)

    @extend_schema(request=StaffLinkSerializer, responses=StaffLinkSerializer, tags=["me"])
    def post(self, request):
        data = StaffLinkSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        link = staff_profile.add_link(
            RequestMeta.from_request(request), request.user, **data.validated_data
        )
        return Response(StaffLinkSerializer(link).data, status=201)


class MyLinkView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=StaffLinkSerializer, responses=StaffLinkSerializer, tags=["me"])
    def patch(self, request, pk):
        data = StaffLinkSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        link = staff_profile.change_link(
            RequestMeta.from_request(request), request.user, pk, **data.validated_data
        )
        return Response(StaffLinkSerializer(link).data)

    @extend_schema(responses={204: None}, tags=["me"])
    def delete(self, request, pk):
        staff_profile.remove_link(RequestMeta.from_request(request), request.user, pk)
        return Response(status=204)


class StaffProfilesView(APIView):
    """Members who appear on the site, for academic affairs to review (owner, 2026-10-30)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(responses=StaffProfileSerializer(many=True), tags=["staff-profiles"])
    def get(self, request):
        if not rbac.can(request.user, "staff_profiles.moderate"):
            raise PermissionDenied()
        members = (
            User.objects.filter(public_profile=True, is_active=True)
            .select_related("photo")
            .prefetch_related("qualifications")
            .order_by("full_name_ar")
        )
        return Response(StaffProfileSerializer(members, many=True).data)


class StaffPhotoVisibilityView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=HiddenSerializer, responses={204: None}, tags=["staff-profiles"])
    def patch(self, request, public_id):
        data = HiddenSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        member = User.objects.filter(public_id=public_id).first()
        if member is None:
            raise NotFound()
        staff_profile.hide_photo(
            RequestMeta.from_request(request), request.user, member, data.validated_data["hidden"]
        )
        return Response(status=204)


class QualificationVisibilityView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=HiddenSerializer, responses={204: None}, tags=["staff-profiles"])
    def patch(self, request, pk):
        data = HiddenSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        staff_profile.hide_qualification(
            RequestMeta.from_request(request), request.user, pk, data.validated_data["hidden"]
        )
        return Response(status=204)


# ─── Public: registration, password reset, activation ─────────────────────


class RegistrationStartView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OTPIPThrottle, OTPTargetThrottle, RegistrationMissThrottle]

    @extend_schema(
        request=RegistrationStartWithSemesterSerializer,
        responses={200: RegistrationStartResponseSerializer},
        tags=["registration"],
    )
    def post(self, request):
        data = RegistrationStartWithSemesterSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        try:
            reg = services.start_registration(**data.validated_data)
        except Invalid as problem:
            if problem.problem_code in services.MISMATCHES:
                RegistrationMissThrottle.count(request, self)
            raise
        return Response(
            {
                "request_id": reg.public_id,
                "detail": gettext("A code was sent to the email."),
            }
        )


class RegistrationVerifyView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OTPIPThrottle]

    @extend_schema(
        request=RegistrationVerifySerializer,
        responses={200: DetailSerializer},
        tags=["registration"],
    )
    def post(self, request):
        data = RegistrationVerifySerializer(data=request.data)
        data.is_valid(raise_exception=True)
        reg = get_object_or_404(RegistrationRequest, public_id=data.validated_data["request_id"])
        services.verify_registration(reg, data.validated_data["code"])
        return Response({"detail": gettext("Email verified.")})


class RegistrationCompleteView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OTPIPThrottle]

    @extend_schema(
        request=RegistrationCompleteSerializer,
        responses={201: RegistrationCompleteResponseSerializer},
        tags=["registration"],
    )
    def post(self, request):
        data = RegistrationCompleteSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        reg = get_object_or_404(RegistrationRequest, public_id=data.validated_data["request_id"])
        state = services.complete_registration(reg, data.validated_data["password"])
        return Response({"status": state}, status=status.HTTP_201_CREATED)


class RegistrationProgramSerializer(serializers.Serializer):
    code = serializers.CharField()
    name_ar = serializers.CharField()
    name_en = serializers.CharField()
    degree_label = serializers.CharField(source="get_degree_display")
    department_name = serializers.CharField(source="department.name_ar")
    # How many semesters the plan has (two a level): the page lists them by level.
    levels_count = serializers.IntegerField()


class RegistrationProgramsView(APIView):
    """The programmes listed on the registration page: open ones and any that still has
    students on file, paused or not (review 2026-11-08)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    # Opened with the page: a class opening it together ran out of the visitors' 30 a minute.
    throttle_classes = [PublicReadThrottle]

    @extend_schema(
        operation_id="registration_programs",
        responses=RegistrationProgramSerializer(many=True),
        tags=["registration"],
    )
    def get(self, request):
        return Response(
            RegistrationProgramSerializer(services.registration_programs(), many=True).data
        )


class RegistrationOptionsView(APIView):
    """What the registration page asks for: the semester of the plan, or not."""

    permission_classes = [AllowAny]
    authentication_classes = []
    # Opened with the page: a class opening it together ran out of the visitors' 30 a minute.
    throttle_classes = [PublicReadThrottle]

    @extend_schema(
        operation_id="registration_options",
        responses=RegistrationOptionsSerializer,
        tags=["registration"],
    )
    def get(self, request):
        return Response({"requires_semester": SystemSettings.load().registration_requires_semester})


class RegistrationReportView(APIView):
    """The student says the account on their record is not theirs (owner, 2026-11-07)."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [IdentityReportThrottle]

    @extend_schema(
        request=IdentityReportCreateSerializer,
        responses={201: DetailSerializer},
        tags=["registration"],
    )
    def post(self, request):
        data = IdentityReportCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.report_identity(**data.validated_data)
        return Response(
            {"detail": gettext("Your report reached the department. They will reply by email.")},
            status=status.HTTP_201_CREATED,
        )


class PasswordForgotView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OTPIPThrottle, OTPTargetThrottle]

    @extend_schema(
        request=PasswordForgotSerializer, responses={200: DetailSerializer}, tags=["auth"]
    )
    def post(self, request):
        data = PasswordForgotSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.start_password_reset(data.validated_data["email"])
        return Response(
            {"detail": gettext("If an account uses this email, a code was sent to it.")}
        )


class PasswordResetView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OTPIPThrottle]

    @extend_schema(
        request=PasswordResetSerializer, responses={200: DetailSerializer}, tags=["auth"]
    )
    def post(self, request):
        data = PasswordResetSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.reset_password(**data.validated_data)
        return Response({"detail": gettext("Password changed. Sign in with the new password.")})


class ChangePasswordView(APIView):
    """A signed-in user changes their own password (also the first step after an admin reset)."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [PasswordCheckThrottle]

    @extend_schema(
        request=ChangePasswordSerializer, responses={200: DetailSerializer}, tags=["auth"]
    )
    def post(self, request):
        data = ChangePasswordSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = services.change_password(
            request.user,
            data.validated_data["current_password"],
            data.validated_data["new_password"],
        )
        # The old tokens just ended; this browser gets fresh ones.
        response = Response({"detail": gettext("Password changed.")})
        _set_auth_cookies(response, services.issue_tokens(user))
        return response


class ActivateView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [OTPIPThrottle]

    @extend_schema(request=ActivateSerializer, responses={200: DetailSerializer}, tags=["auth"])
    def post(self, request):
        data = ActivateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        services.activate(data.validated_data["token"], data.validated_data["password"])
        return Response({"detail": gettext("Account activated. You can sign in now.")})


# ─── Staff: users and roles ───────────────────────────────────────────────


class UserViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """The college's accounts, read by every holder of users.view (docs/roles-matrix.md);
    changes follow who-appoints-whom (docs/03 §6)."""

    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated, capability("users.view")]
    lookup_field = "public_id"
    search_fields = ["email", "full_name_ar", "full_name_en"]
    filterset_fields = ["is_active"]

    @extend_schema(parameters=[OpenApiParameter("role", str, required=False)])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    def get_queryset(self):
        queryset = User.objects.select_related("student_record", "photo").prefetch_related(
            "role_assignments__department", "role_assignments__program"
        )
        # ?role=registrar: one role's accounts, filtered by the server (review 2026-09-29, P3).
        role = self.request.query_params.get("role")
        if role in Role.values:
            queryset = queryset.filter(role_assignments__role=role).distinct()
        # Everyone who holds users.view reads every account: the admin and the supervisor, the
        # head registrar and academic affairs (docs/roles-matrix.md `all`; owner, 2026-11-06).
        # Reading only: changing an account is still who-appoints-whom (rbac.CREATABLE_ACCOUNTS,
        # GRANTS), checked in each write's service.
        return queryset

    @extend_schema(request=UserCreateSerializer, responses={201: UserSerializer})
    def create(self, request):
        data = UserCreateSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        values = data.validated_data
        department = values.pop("department", None)
        program = values.pop("program", None)
        user = services.create_staff_account(
            RequestMeta.from_request(request),
            role=Role(values.pop("role")),
            department_id=department.pk if department else None,
            program_id=program.pk if program else None,
            **values,
        )
        return Response(
            UserSerializer(user, context={"request": request}).data, status=status.HTTP_201_CREATED
        )

    def get_permissions(self):
        if self.action in ("create", "set_active", "reset_password", "destroy", "partial_update"):
            # Governed by rbac.CREATABLE_ACCOUNTS (checked in the service).
            return [IsAuthenticated()]
        return super().get_permissions()

    @extend_schema(request=UserProfileAdminSerializer, responses=UserSerializer)
    def partial_update(self, request, public_id=None):
        """The system admin edits a user's profile (owner, 2026-10-30): name, email, phone,
        titles, research interests, photo — not the person's consent to appear on the site."""
        target = get_object_or_404(User, public_id=public_id)
        data = UserProfileAdminSerializer(data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        user = services.update_profile(
            RequestMeta.from_request(request), target, **data.validated_data
        )
        return Response(UserSerializer(user, context={"request": request}).data)

    def destroy(self, request, public_id=None):
        """Delete an account, whatever it did: what it made stays (services.delete_account)."""
        target = get_object_or_404(User, public_id=public_id)
        services.delete_account(RequestMeta.from_request(request), target)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses=TemporaryPasswordSerializer)
    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, public_id=None):
        """The system admin sets a temporary password; it is shown once and must be changed."""
        target = get_object_or_404(User, public_id=public_id)
        temporary = services.admin_reset_password(RequestMeta.from_request(request), target)
        response = Response({"temporary_password": temporary})
        response["Cache-Control"] = "no-store"
        return response

    @extend_schema(request=UserActiveSerializer, responses=UserSerializer)
    @action(detail=True, methods=["post"], url_path="set-active")
    def set_active(self, request, public_id=None):
        target = get_object_or_404(User, public_id=public_id)
        data = UserActiveSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = services.set_active(
            RequestMeta.from_request(request), target, data.validated_data["is_active"]
        )
        return Response(UserSerializer(user, context={"request": request}).data)


class RoleAssignmentViewSet(
    mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet
):
    """Grant and revoke roles, following who-appoints-whom (docs/03 §6)."""

    serializer_class = RoleAssignmentDetailSerializer
    permission_classes = [IsAuthenticated]
    filterset_fields = ["role", "department"]

    def get_queryset(self):
        grantable = rbac.grantable_roles(self.request.user)
        return RoleAssignment.objects.select_related("user", "department", "program").filter(
            role__in=[r.value for r in grantable]
        )

    def list(self, request, *args, **kwargs):
        if not rbac.grantable_roles(request.user):
            raise PermissionDenied()
        return super().list(request, *args, **kwargs)

    @extend_schema(
        responses=inline_serializer(
            "RoleCounts", {"counts": serializers.DictField(child=serializers.IntegerField())}
        )
    )
    @action(detail=False, methods=["get"])
    def counts(self, request):
        """How many assignments each grantable role has — one query for the admin home."""
        if not rbac.grantable_roles(request.user):
            raise PermissionDenied()
        rows = self.get_queryset().order_by().values("role").annotate(n=Count("id"))
        return Response({"counts": {row["role"]: row["n"] for row in rows}})

    @extend_schema(request=RoleGrantSerializer, responses={201: RoleAssignmentDetailSerializer})
    def create(self, request):
        data = RoleGrantSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        department = data.validated_data.get("department")
        program = data.validated_data.get("program")
        assignment = services.grant_role(
            RequestMeta.from_request(request),
            data.validated_data["user"],
            Role(data.validated_data["role"]),
            department.pk if department else None,
            program.pk if program else None,
        )
        return Response(
            RoleAssignmentDetailSerializer(assignment).data, status=status.HTTP_201_CREATED
        )

    def perform_destroy(self, instance):
        services.revoke_role(RequestMeta.from_request(self.request), instance)


class RegistrationRequestViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Student accounts waiting for approval (docs/02 D12)."""

    serializer_class = RegistrationRequestSerializer
    permission_classes = [IsAuthenticated, capability("registration.approve")]
    lookup_field = "public_id"
    filterset_fields = {"status": ["exact"], "student_record__department": ["exact"]}
    search_fields = ["student_record__university_number", "student_record__full_name_ar", "email"]

    def get_queryset(self):
        queryset = RegistrationRequest.objects.filter(
            ~Q(status=RegistrationRequest.Status.OTP_PENDING),
            ~Q(status=RegistrationRequest.Status.VERIFIED),
            student_record__isnull=False,
        ).select_related("student_record__program")
        scope = rbac.scope_for(self.request.user, "registration.approve")
        return scope.filter(queryset, "student_record__department", "student_record__program")

    @extend_schema(
        request=RegistrationDecisionSerializer, responses={200: RegistrationRequestSerializer}
    )
    @action(detail=True, methods=["post"])
    def decide(self, request, public_id=None):
        data = RegistrationDecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        reg = services.decide_registration(
            RequestMeta.from_request(request),
            self.get_object(),
            data.validated_data["approve"],
            data.validated_data.get("reason", ""),
        )
        return Response(RegistrationRequestSerializer(reg).data)


class IdentityReportViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Reports that an account was made on someone else's record; same deciders as approvals."""

    serializer_class = IdentityReportSerializer
    permission_classes = [IsAuthenticated, capability("registration.approve")]
    lookup_field = "public_id"
    filterset_fields = ["status"]
    search_fields = ["student_record__university_number", "student_record__full_name_ar"]

    def get_queryset(self):
        queryset = IdentityReport.objects.select_related("student_record__program", "account")
        scope = rbac.scope_for(self.request.user, "registration.approve")
        return scope.filter(queryset, "student_record__department", "student_record__program")

    @extend_schema(request=IdentityDecisionSerializer, responses={200: IdentityReportSerializer})
    @action(detail=True, methods=["post"])
    def decide(self, request, public_id=None):
        data = IdentityDecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        report = services.decide_identity_report(
            RequestMeta.from_request(request),
            self.get_object(),
            data.validated_data["uphold"],
            data.validated_data.get("reason", ""),
        )
        return Response(IdentityReportSerializer(report).data)
