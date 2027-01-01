from django.db import models
from django.utils import timezone

from apps.common.fields import EncryptedCharField


class Member(models.Model):
    """Platform member (regular user, content moderator, safety or administrator)."""

    ROLE_CHOICES = (
        ("member", "member"),
        ("moderator", "moderator"),
        ("safety", "safety"),
        ("admin", "admin"),
    )
    email = models.EmailField(max_length=190, unique=True)
    password_hash = models.CharField(max_length=255)
    nickname = models.CharField(max_length=120)
    bio = models.CharField(max_length=500, default="")
    phone = EncryptedCharField(max_length=512)
    id_number = EncryptedCharField(max_length=512)
    avatar_key = models.CharField(max_length=64, default="")
    role = models.CharField(max_length=16, default="member")
    status = models.CharField(max_length=16, default="active")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "accounts_member"


class AuthToken(models.Model):
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name="tokens", db_column="member_id")
    token = models.CharField(max_length=128)
    created_at = models.DateTimeField(default=timezone.now)
    revoked_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_authtoken"
        indexes = [
            models.Index(fields=["token"], name="ix_auth_token_digest"),
            models.Index(fields=["member", "revoked_at", "expires_at"], name="ix_auth_token_member"),
        ]


class LoginAttempt(models.Model):
    email = models.CharField(max_length=190)
    ip = models.CharField(max_length=64)
    failed_count = models.IntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    last_failed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "accounts_loginattempt"
        constraints = [models.UniqueConstraint(fields=("email", "ip"), name="uq_loginattempt_email_ip")]
