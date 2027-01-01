from django.db import models
from django.utils import timezone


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
    phone = models.CharField(max_length=32)
    id_number = models.CharField(max_length=64)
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

    class Meta:
        db_table = "accounts_authtoken"
