"""Alternative bearer-token authentication (raw SQL join + explicit decryption)."""
from django.db import connection
from django.utils import timezone
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.permissions import BasePermission

from apps.accounts.models import Member
from apps.common.crypto import decrypt_field, hash_token


def lookup_token(raw_token):
    if not raw_token:
        return None
    with connection.cursor() as cur:
        cur.execute(
            "SELECT m.id, m.email, m.password_hash, m.nickname, m.bio, m.phone, m.id_number, m.avatar_key, "
            "m.role, m.status, m.created_at FROM accounts_authtoken t JOIN accounts_member m ON m.id = t.member_id "
            "WHERE t.token = %s AND t.revoked_at IS NULL AND t.expires_at > %s AND m.status = 'active'",
            [hash_token(raw_token), timezone.now()],
        )
        row = cur.fetchone()
    if row is None:
        return None
    return Member(
        id=row[0], email=row[1], password_hash=row[2], nickname=row[3], bio=row[4],
        phone=decrypt_field(row[5]), id_number=decrypt_field(row[6]), avatar_key=row[7],
        role=row[8], status=row[9], created_at=row[10],
    )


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
