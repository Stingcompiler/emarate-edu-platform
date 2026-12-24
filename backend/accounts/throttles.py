import hashlib

from core.throttles import SimpleRateThrottle, UserRateThrottle


class _PerIPThrottle(SimpleRateThrottle):
    """Keyed on the client address whether or not the caller is signed in.

    DRF's ``AnonRateThrottle`` skips signed-in callers, so a student with a session
    could try passwords or codes for other accounts without any limit.
    """

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LoginThrottle(_PerIPThrottle):
    """Per IP, regardless of the account tried (docs/05 §7: 60/minute). A lab signs in from one
    address; guessing one account's password is stopped by its own lock."""

    scope = "login"


class SessionThrottle(_PerIPThrottle):
    """What every browser asks for around a sign-in and every quarter of an hour after it: the
    CSRF cookie and a new access token. Neither checks a password. Under the visitors' 30 a
    minute, one shared address ran out of it before it ran out of sign-ins."""

    scope = "session"


class PasswordCheckThrottle(UserRateThrottle):
    """A signed-in user typing their own password again (changing it, a backup, a deletion).
    Per user: nobody else at the same address is held up by it."""

    scope = "password_check"


class OTPIPThrottle(_PerIPThrottle):
    """The steps of a code, per IP: many students share one (2026-12-24)."""

    scope = "otp_ip"


class RegistrationMissThrottle(_PerIPThrottle):
    """Counts only the registrations whose details match no student (``count``): a lab of
    students registers freely, and trying one number after another stays slow."""

    scope = "registration_miss"

    def throttle_success(self):
        return True  # asked before the answer is known: nothing to count yet

    @classmethod
    def count(cls, request, view) -> None:
        throttle = cls()
        if throttle.allow_request(request, view):
            throttle.history.insert(0, throttle.now)
            throttle.cache.set(throttle.key, throttle.history, throttle.duration)


class IdentityReportThrottle(_PerIPThrottle):
    scope = "identity_report"


class OTPTargetThrottle(SimpleRateThrottle):
    """Per email address, so one inbox can't be flooded from many IPs (5/hour)."""

    scope = "otp"

    def get_cache_key(self, request, view):
        # A body that isn't an object (e.g. a JSON list) has no email; the view answers 400.
        data = request.data if hasattr(request.data, "get") else {}
        email = data.get("email")
        if not isinstance(email, str) or not email.strip():
            return None
        # Hashed: user input never becomes a raw cache key.
        ident = hashlib.sha256(email.strip().lower().encode()).hexdigest()
        return self.cache_format % {"scope": self.scope, "ident": ident}
