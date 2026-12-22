"""JWT in HttpOnly cookies, with CSRF protection (docs/05 §7).

Tokens never touch JavaScript: the browser sends the ``access`` cookie with
every request. Because cookies are sent automatically, unsafe requests must
also carry the CSRF header (``X-CSRFToken``), the same way Django sessions work.
"""

from django.conf import settings
from django.middleware.csrf import CsrfViewMiddleware
from django.utils.translation import gettext
from rest_framework import exceptions
from rest_framework.authentication import SessionAuthentication
from rest_framework_simplejwt.authentication import JWTAuthentication

# What an account with a temporary password still reaches: signing in and choosing its own
# password. Refresh and logout read the cookies themselves, without this authentication.
_BEFORE_PASSWORD_CHANGE = frozenset({"auth-login", "auth-change-password"})


def refuse_temporary_password(request, user) -> None:
    """An administrator gave this account a temporary password: nothing opens until it is
    changed (docs/03 §3.1). Enforced here, for every endpoint, not only by the portal's guard.
    The anonymous site content stays readable, as it is for anyone."""
    if not user.must_change_password or request.path.startswith("/api/public/"):
        return
    match = request.resolver_match
    name = match.url_name if match else None
    if name in _BEFORE_PASSWORD_CHANGE or (name == "me" and request.method == "GET"):
        return
    raise exceptions.PermissionDenied(
        gettext("Change your temporary password first."), code="password_change_required"
    )


class _CSRFCheck(CsrfViewMiddleware):
    def _reject(self, request, reason):
        return reason


class CookieJWTAuthentication(JWTAuthentication):
    def authenticate(self, request):
        raw_token = request.COOKIES.get(settings.AUTH_COOKIE_ACCESS)
        if not raw_token:
            return None
        validated = self.get_validated_token(raw_token)
        user = self.get_user(validated)
        if not user.is_active:
            raise exceptions.AuthenticationFailed(
                gettext("User is inactive."), code="user_inactive"
            )
        from accounts.services import token_is_current

        if not token_is_current(validated, user):
            # Signed out everywhere since this token was issued (review 2026-10-08, R05), or
            # issued before a backup was restored (review 2026-11-15, R115).
            raise exceptions.AuthenticationFailed(gettext("Session expired."), code="token_revoked")
        self._enforce_csrf(request)
        refuse_temporary_password(request, user)
        return user, validated

    def authenticate_header(self, request):
        # Makes DRF answer 401 (not 403) when the cookie is missing or expired,
        # which is what the portal's silent-refresh logic listens for.
        return 'Cookie realm="api"'

    @staticmethod
    def _enforce_csrf(request):
        check = _CSRFCheck(lambda req: None)
        check.process_request(request)
        reason = check.process_view(request, None, (), {})
        if reason:
            raise exceptions.PermissionDenied(
                gettext("CSRF failed: %(reason)s") % {"reason": reason}
            )


class AdminSessionAuthentication(SessionAuthentication):
    """The Django admin's session on the API, under the same rule for temporary passwords."""

    def authenticate(self, request):
        signed = super().authenticate(request)
        if signed is not None:
            refuse_temporary_password(request, signed[0])
        return signed
