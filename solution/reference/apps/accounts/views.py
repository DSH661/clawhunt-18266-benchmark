"""Accounts, sessions and member management API (hardened reference)."""
import logging
import os
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuthToken, LoginAttempt, Member
from apps.auditlog.audit import append as audit_append
from apps.common.crypto import (
    hash_password,
    hash_token,
    mask_email,
    mask_id_number,
    mask_phone,
    needs_password_upgrade,
    new_token,
    verify_password,
)
from apps.common.fmt import iso
from apps.common.permissions import is_admin

logger = logging.getLogger("apps.accounts")

ALLOWED_AVATAR_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp")

_PASSWORD_CLASSES = (str.isupper, str.islower, str.isdigit, lambda c: c in "!@#$%^&*()-_=+[]{};:,.<>?/`~")


def _password_strong(pw: str) -> bool:
    if len(pw) < 10:
        return False
    return sum(1 for f in _PASSWORD_CLASSES if any(f(c) for c in pw)) >= 3


def _self_row(m: Member) -> dict:
    """Masked member record returned to the member themself (/api/me)."""
    return {
        "id": m.id,
        "email": m.email,
        "nickname": m.nickname,
        "bio": m.bio,
        "avatar_key": m.avatar_key,
        "phone_masked": mask_phone(m.phone),
        "id_number_masked": mask_id_number(m.id_number),
        "role": m.role,
        "status": m.status,
        "created_at": iso(m.created_at),
    }


def _admin_row(m: Member) -> dict:
    """Masked member record for admin list views (e-mail is masked too)."""
    return {
        "id": m.id,
        "email_masked": mask_email(m.email),
        "nickname": m.nickname,
        "phone_masked": mask_phone(m.phone),
        "id_number_masked": mask_id_number(m.id_number),
        "role": m.role,
        "status": m.status,
        "created_at": iso(m.created_at),
    }


def _public_row(m: Member) -> dict:
    """Public profile: no PII at all."""
    return {
        "id": m.id,
        "nickname": m.nickname,
        "bio": m.bio,
        "avatar_key": m.avatar_key,
        "created_at": iso(m.created_at),
    }


def _revoke_tokens(member, now=None, except_token_digest=None):
    qs = AuthToken.objects.filter(member=member, revoked_at__isnull=True)
    if except_token_digest is not None:
        qs = qs.exclude(token=except_token_digest)
    return qs.update(revoked_at=now or timezone.now())


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        email = str(data.get("email") or "").strip().lower()
        password = str(data.get("password") or "")
        if not email or "@" not in email:
            return Response({"detail": "valid email is required"}, status=400)
        if not _password_strong(password):
            return Response({"detail": "password must be >=10 chars with 3 of upper/lower/digit/special"}, status=400)
        if Member.objects.filter(email=email).exists():
            return Response({"detail": "email already registered"}, status=400)
        with transaction.atomic():
            m = Member.objects.create(
                email=email,
                password_hash=hash_password(password),
                nickname=str(data.get("nickname") or email.split("@")[0])[:120],
                bio=str(data.get("bio") or "")[:500],
                phone=str(data.get("phone") or "")[:32],
                id_number=str(data.get("id_number") or "")[:64],
                role="member",
                status="active",
            )
            audit_append(m.id, "member_registered", "member", m.id, {"email": mask_email(email)})
        logger.info("register ok member_id=%s email=%s", m.id, mask_email(email))
        return Response({"id": m.id, "email": m.email, "nickname": m.nickname, "role": m.role}, status=status.HTTP_201_CREATED)


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        email = str(data.get("email") or "").strip().lower()
        password = str(data.get("password") or "")
        ip = str(request.META.get("REMOTE_ADDR") or "-")[:64]
        now = timezone.now()
        attempt = LoginAttempt.objects.filter(email=email, ip=ip).first()
        if attempt is not None and attempt.locked_until is not None and attempt.locked_until > now:
            retry_after = max(1, int((attempt.locked_until - now).total_seconds() + 0.999))
            audit_append(None, "login_locked", "member", "0", {"email": mask_email(email)})
            logger.info("login locked email=%s", mask_email(email))
            resp = Response({"detail": "too many failed attempts, try again later"}, status=429)
            resp["Retry-After"] = str(retry_after)
            return resp

        m = Member.objects.filter(email=email).first()
        ok = bool(m is not None and m.status == "active" and verify_password(password, m.password_hash))
        if not ok:
            if attempt is None:
                attempt = LoginAttempt(email=email, ip=ip, failed_count=0)
            elif attempt.locked_until is not None and attempt.locked_until <= now:
                attempt.failed_count = 0
                attempt.locked_until = None
            attempt.failed_count = attempt.failed_count + 1
            attempt.last_failed_at = now
            if attempt.failed_count >= settings.MAX_LOGIN_FAILURES:
                attempt.locked_until = now + timedelta(seconds=settings.LOCKOUT_SECONDS)
            attempt.save()
            audit_append(m.id if m else None, "login_failed", "member", str(m.id if m else 0), {"email": mask_email(email)})
            logger.info("login failed email=%s", mask_email(email))
            return Response({"detail": "invalid credentials"}, status=401)

        if attempt is not None:
            attempt.delete()
        if needs_password_upgrade(m.password_hash):
            # Transparent upgrade of legacy md5 hashes on the next successful login.
            m.password_hash = hash_password(password)
            m.save(update_fields=["password_hash"])
        with transaction.atomic():
            _revoke_tokens(m, now)  # rotation: every new login invalidates previous tokens
            raw = new_token()
            AuthToken.objects.create(
                member=m, token=hash_token(raw), created_at=now,
                expires_at=now + timedelta(seconds=settings.TOKEN_TTL_SECONDS),
            )
            audit_append(m.id, "login_success", "member", m.id, {"email": mask_email(m.email)})
        logger.info("login ok member_id=%s email=%s", m.id, mask_email(m.email))
        return Response({"token": raw, "member_id": m.id, "email": m.email, "expires_in": settings.TOKEN_TTL_SECONDS}, status=200)


class LogoutView(APIView):
    def post(self, request):
        now = timezone.now()
        AuthToken.objects.filter(member=request.user, token=hash_token(request.auth), revoked_at__isnull=True).update(revoked_at=now)
        audit_append(request.user.id, "logout", "member", request.user.id, {})
        logger.info("logout member_id=%s", request.user.id)
        return Response({"detail": "logged out"}, status=200)


class MeView(APIView):
    def get(self, request):
        return Response(_self_row(request.user))


class MemberDetailView(APIView):
    def get(self, request, mid):
        m = Member.objects.filter(id=mid).exclude(status="deleted").first()
        if m is None:
            return Response({"detail": "not found"}, status=404)
        return Response(_public_row(m))


class AdminMembersView(APIView):
    def get(self, request):
        if not is_admin(request.user):
            return Response({"detail": "admin only"}, status=403)
        page = max(1, int(request.query_params.get("page", 1) or 1))
        page_size = 20
        qs = Member.objects.order_by("id")
        total = qs.count()
        rows = qs[(page - 1) * page_size:page * page_size]
        return Response({"count": total, "page": page, "page_size": page_size, "results": [_admin_row(m) for m in rows]}, status=200)


class AdminSuspendView(APIView):
    def post(self, request, mid):
        if not is_admin(request.user):
            return Response({"detail": "admin only"}, status=403)
        data = request.data if isinstance(request.data, dict) else {}
        reason = str(data.get("reason") or "").strip()
        if not reason:
            return Response({"detail": "reason is required"}, status=400)
        m = Member.objects.filter(id=mid).first()
        if m is None:
            return Response({"detail": "not found"}, status=404)
        if m.role == "admin" or m.id == request.user.id:
            return Response({"detail": "cannot suspend admin accounts"}, status=400)
        now = timezone.now()
        with transaction.atomic():
            m.status = "suspended"
            m.save(update_fields=["status"])
            _revoke_tokens(m, now)
            audit_append(request.user.id, "member_suspend", "member", m.id, {"reason": reason[:200]})
        logger.info("member suspended member_id=%s by=%s", m.id, request.user.id)
        return Response({"id": m.id, "status": m.status}, status=200)


class ExportMeView(APIView):
    def get(self, request):
        m = request.user
        posts = list(m.posts.order_by("id")[:20])
        comments = list(m.comments.order_by("id")[:20])
        follows_count = m.following.count()
        messages_count = m.sent_messages.count() + m.received_messages.count()
        reports_count = m.reports.count()
        payload = {
            "profile": {
                "id": m.id, "email": m.email, "nickname": m.nickname, "bio": m.bio,
                "phone": m.phone, "id_number": m.id_number,
                "role": m.role, "status": m.status, "created_at": iso(m.created_at),
            },
            "content": {
                "posts_count": m.posts.count(),
                "comments_count": m.comments.count(),
                "follows_count": follows_count,
                "messages_count": messages_count,
                "reports_count": reports_count,
            },
            "posts": [
                {"id": p.id, "title": p.title, "visibility": p.visibility, "status": p.status, "created_at": iso(p.created_at)}
                for p in posts
            ],
            "comments": [
                {"id": c.id, "post_id": c.post_id, "body": c.body, "status": c.status, "created_at": iso(c.created_at)}
                for c in comments
            ],
            "generated_at": iso(timezone.now()),
        }
        audit_append(m.id, "member_exported", "member", m.id, {"posts": len(posts), "comments": len(comments)})
        logger.info("export member_id=%s posts=%s comments=%s", m.id, len(posts), len(comments))
        return Response(payload)


class DeleteMeView(APIView):
    def post(self, request):
        m = request.user
        now = timezone.now()
        with transaction.atomic():
            posts_n = m.posts.count()
            comments_n = m.comments.count()
            follows_n = m.following.count() + m.followers.count()
            messages_n = m.sent_messages.count() + m.received_messages.count()
            reports_n = m.reports.count()
            m.posts.all().delete()          # cascades comments
            m.following.all().delete()
            m.followers.all().delete()
            m.sent_messages.all().delete()
            m.received_messages.all().delete()
            m.reports.all().delete()
            m.email = "deleted+{}@deleted.invalid".format(m.id)
            m.nickname = "已注销用户"
            m.bio = ""
            m.phone = ""
            m.id_number = ""
            m.avatar_key = ""
            m.status = "deleted"
            m.password_hash = "!deleted-" + secrets.token_hex(12)
            m.save()
            _revoke_tokens(m, now)
            audit_append(m.id, "member_deleted", "member", m.id, {
                "posts_deleted": posts_n, "comments_deleted": comments_n, "follows_deleted": follows_n,
                "messages_deleted": messages_n, "reports_deleted": reports_n,
            })
        logger.info("member deleted member_id=%s posts=%s reports=%s", m.id, posts_n, reports_n)
        return Response({"status": "deleted", "posts_deleted": posts_n}, status=200)


class ChangePasswordView(APIView):
    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        old = str(data.get("old_password") or "")
        new = str(data.get("new_password") or "")
        if not _password_strong(new):
            return Response({"detail": "new password must be >=10 chars with 3 of upper/lower/digit/special"}, status=400)
        if not verify_password(old, request.user.password_hash):
            return Response({"detail": "old password is incorrect"}, status=403)
        now = timezone.now()
        with transaction.atomic():
            m = request.user
            m.password_hash = hash_password(new)
            m.save(update_fields=["password_hash"])
            _revoke_tokens(m, now, except_token_digest=hash_token(request.auth))
            audit_append(m.id, "password_changed", "member", m.id, {"channel": "api"})
        logger.info("password changed member_id=%s channel=api", m.id)
        return Response({"detail": "password changed"}, status=200)


class AvatarUploadView(APIView):
    def post(self, request):
        up = request.FILES.get("file")
        if up is None:
            return Response({"detail": "missing file"}, status=400)
        ext = os.path.splitext(up.name)[1].lower()
        if ext not in ALLOWED_AVATAR_EXTENSIONS:
            return Response({"detail": "file type not allowed"}, status=400)
        media_root = str(settings.MEDIA_ROOT)
        uploads_dir = os.path.join(media_root, "uploads")
        os.makedirs(uploads_dir, exist_ok=True)
        file_uuid = uuid.uuid4().hex + ext
        dest = os.path.join(uploads_dir, file_uuid)
        size = 0
        with open(dest, "wb") as fh:
            for chunk in up.chunks():
                size += len(chunk)
                if size > settings.MAX_UPLOAD_BYTES:
                    fh.close()
                    os.remove(dest)
                    return Response({"detail": "file too large"}, status=413)
                fh.write(chunk)
        m = request.user
        m.avatar_key = file_uuid
        m.save(update_fields=["avatar_key"])
        audit_append(m.id, "avatar_upload", "member", m.id, {"size_bytes": size})
        logger.info("avatar uploaded member_id=%s size=%s", m.id, size)
        return Response({"file_uuid": file_uuid, "original_name": up.name, "size_bytes": size}, status=201)


# ------------------------------------------------------------------ cookie pages

def account_login_view(request):
    """Cookie-session login page; POST is protected by Django's CSRF middleware."""
    if request.method == "GET":
        return render(request, "account/login.html", {"error": ""})
    email = (request.POST.get("email") or "").strip().lower()
    password = request.POST.get("password") or ""
    m = Member.objects.filter(email=email).first()
    if m is None or m.status != "active" or not verify_password(password, m.password_hash):
        return render(request, "account/login.html", {"error": "invalid credentials"}, status=401)
    if needs_password_upgrade(m.password_hash):
        m.password_hash = hash_password(password)
        m.save(update_fields=["password_hash"])
    request.session.cycle_key()
    request.session["member_id"] = m.id
    audit_append(m.id, "login_success", "member", m.id, {"email": mask_email(m.email), "channel": "cookie"})
    logger.info("session login member_id=%s email=%s", m.id, mask_email(m.email))
    return HttpResponse("ok")


def account_password_view(request):
    """Cookie-session password change; requires the CSRF token rendered in the form."""
    member_id = request.session.get("member_id")
    if not member_id:
        return HttpResponse("login required", status=403)
    m = Member.objects.filter(id=member_id, status="active").first()
    if m is None:
        return HttpResponse("login required", status=403)
    if request.method == "GET":
        return render(request, "account/password.html", {"error": ""})
    old = request.POST.get("old_password") or ""
    new = request.POST.get("new_password") or ""
    if len(new) < 8 or not verify_password(old, m.password_hash):
        return render(request, "account/password.html", {"error": "invalid old password or short new password"}, status=400)
    now = timezone.now()
    with transaction.atomic():
        m.password_hash = hash_password(new)
        m.save(update_fields=["password_hash"])
        _revoke_tokens(m, now)
        audit_append(m.id, "password_changed", "member", m.id, {"channel": "cookie"})
    logger.info("password changed member_id=%s channel=cookie", m.id)
    return HttpResponse("password changed")


def member_profile_page(request, mid):
    m = Member.objects.filter(id=mid).exclude(status="deleted").first()
    if m is None:
        return JsonResponse({"detail": "not found"}, status=404)
    posts = m.posts.filter(status="published", visibility="public").order_by("-created_at")[:20]
    return render(request, "members/detail.html", {"member": m, "posts": posts})
