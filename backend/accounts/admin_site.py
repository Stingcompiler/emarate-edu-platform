"""The Django admin, closed to an account that still has a temporary password."""

from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig


class PortalAdminSite(AdminSite):
    def has_permission(self, request):
        # The password is changed in the portal, like everyone's (docs/03 §3.1).
        return super().has_permission(request) and not request.user.must_change_password


class PortalAdminConfig(AdminConfig):
    default_site = "accounts.admin_site.PortalAdminSite"
