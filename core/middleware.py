"""
Core middleware — activity logging + active-club context
"""
from django.utils.deprecation import MiddlewareMixin


class ClubContextMiddleware(MiddlewareMixin):
    """
    Attach request.active_club on every authenticated request.

    Priority:
      1. session["active_club_id"]  – user explicitly switched clubs
      2. User's primary club        – is_primary=True on UserClubAccess
      3. First accessible club      – earliest granted_at
      4. None                       – super-admin with no club access or anonymous
    """

    _SKIP_PREFIXES = ("/static/", "/media/", "/admin/", "/favicon")

    def process_request(self, request):
        path = request.path_info
        if any(path.startswith(p) for p in self._SKIP_PREFIXES):
            request.active_club = None
            return

        if not request.user.is_authenticated:
            request.active_club = None
            return

        from organizations.models import UserClubAccess

        club_id = request.session.get("active_club_id")
        active_club = None

        if club_id:
            try:
                access = UserClubAccess.objects.select_related("club").get(
                    user=request.user, club_id=club_id, club__is_active=True
                )
                active_club = access.club
            except UserClubAccess.DoesNotExist:
                request.session.pop("active_club_id", None)
                request.session.pop("active_club_name", None)

        if active_club is None:
            access = (
                UserClubAccess.objects.select_related("club")
                .filter(user=request.user, club__is_active=True)
                .order_by("-is_primary", "granted_at")
                .first()
            )
            if access:
                active_club = access.club
                request.session["active_club_id"] = access.club.pk
                request.session["active_club_name"] = access.club.name

        request.active_club = active_club


class ActivityLogMiddleware(MiddlewareMixin):
    """Light middleware; actual logging done in views via ActivityLog.log()."""

    SKIP_PATHS = ("/static/", "/media/", "/admin/jsi18n/", "/favicon")

    def process_request(self, request):
        request._client_ip = self._get_client_ip(request)

    @staticmethod
    def _get_client_ip(request):
        x_forwarded = request.META.get("HTTP_X_FORWARDED_FOR")
        if x_forwarded:
            return x_forwarded.split(",")[0].strip()
        return request.META.get("REMOTE_ADDR")


class FreeVersionMiddleware:
    """Redirects Pro-only URL namespaces to the upgrade page."""
    SKIP_PREFIXES = ("/static/", "/media/", "/admin/", "/accounts/", "/favicon")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        # request.resolver_match is only available here, not in __call__.
        from django.conf import settings
        path = request.path_info
        if any(path.startswith(p) for p in self.SKIP_PREFIXES):
            return None
        match = request.resolver_match
        locked = getattr(settings, "FREE_EDITION_LOCKED_NAMESPACES", frozenset())
        if match and match.namespace and match.namespaces[0] in locked:
            from django.shortcuts import redirect
            from django.urls import reverse
            return redirect(reverse("core:upgrade"))
        return None


class FanAccessMiddleware:
    """
    Deny-by-default for Fan / Investor accounts.

    Anyone can self-register, and self-registration always creates a
    Fan / Investor account, so these accounts must never reach club data.
    They may only use the fan portal, their own account pages and the public
    pages listed below; every other page redirects to the fan portal.

    Runs in process_view, because request.resolver_match is only set after
    URL resolution (it is still None inside __call__).
    """
    FAN_ALLOWED_NAMESPACES = frozenset({"fans", "accounts"})
    FAN_ALLOWED_VIEWS = frozenset({
        ("core", "landing"), ("core", "help"), ("core", "upgrade"),
        ("core", "public_faq"), ("core", "terms"), ("core", "privacy"),
        ("core", "contact"), ("core", "notifications"),
        ("core", "notif_read"), ("core", "notif_read_all"),
    })

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        user = getattr(request, "user", None)
        if not (user and user.is_authenticated and user.is_fan_investor):
            return None
        match = request.resolver_match
        if match is None or not match.namespace:
            return None  # non-namespaced: offline page, i18n, admin (is_staff-gated)
        top = match.namespaces[0] if match.namespaces else match.namespace
        if top in self.FAN_ALLOWED_NAMESPACES or (top, match.url_name) in self.FAN_ALLOWED_VIEWS:
            return None
        from django.contrib import messages
        from django.shortcuts import redirect
        from django.utils.translation import gettext as _
        messages.warning(request, _("This area is for club staff only. You have been redirected to your fan portal."))
        return redirect("fans:portal")
