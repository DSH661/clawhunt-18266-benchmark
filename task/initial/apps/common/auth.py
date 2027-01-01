"""Bearer-token authentication and default API permission for DRF views."""
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from apps.accounts.models import AuthToken


def lookup_token(raw_token):
    """Return the active Member for a raw bearer token, or None."""
    if not raw_token:
        return None
    row = AuthToken.objects.select_related("member").filter(token=raw_token).first()
    if row is None:
        return None
    if row.member.status != "active":
        return None
    return row.member


class BearerAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return None
        raw = header[7:].strip()
        member = lookup_token(raw)
        if member is None:
            raise AuthenticationFailed("invalid or expired token")
        return (member, raw)

    def authenticate_header(self, request):
        return 'Bearer realm="nest"'


class IsMember(BasePermission):
    def has_permission(self, request, view):
        return getattr(request, "user", None) is not None
