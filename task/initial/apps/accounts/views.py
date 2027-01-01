"""Accounts API and cookie pages (initial workspace: intentionally insecure)."""
import logging
import os
import uuid

from django.contrib.sessions.models import Session
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuthToken, Member
from apps.common.auth import BearerAuthentication, IsMember
from apps.common.crypto import hash_password, new_token, verify_password
from apps.common.errors import error_response, json_body
from apps.common.fmt import iso

logger = logging.getLogger("apps.accounts")


def _member_row(m):
    return {
        "id": m.id,
        "email": m.email,
        "nickname": m.nickname,
        "bio": m.bio,
        "avatar_key": m.avatar_key,
        "phone": m.phone,
        "id_number": m.id_number,
        "role": m.role,
        "status": m.status,
        "created_at": iso(m.created_at),
    }


def _issue_token(member):
    raw = new_token()
    AuthToken.objects.create(member=member, token=raw)
    return raw


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        data = json_body(request)
        email = str(data.get("email", "")).strip()
        password = str(data.get("password", ""))
        nickname = str(data.get("nickname", "")).strip() or email.split("@")[0]
        if not email or "@" not in email or not password:
            return error_response("invalid request", status=400)
        if Member.objects.filter(email=email).exists():
            return error_response("email already registered", status=400)
        m = Member.objects.create(
            email=email,
            password_hash=hash_password(password),
            nickname=nickname,
            bio=str(data.get("bio", ""))[:500],
            phone=str(data.get("phone", ""))[:32],
            id_number=str(data.get("id_number", ""))[:64],
            role="member",
            status="active",
        )
        logger.info("register member=%s phone=%s id=%s", m.email, m.phone, m.id)
        return Response({"id": m.id, "email": m.email, "nickname": m.nickname, "role": m.role}, status=201)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = []

    def post(self, request):
        data = json_body(request)
        email = str(data.get("email", "")).strip()
        password = str(data.get("password", ""))
        try:
            m = Member.objects.get(email=email)
        except Member.DoesNotExist:
            return error_response("invalid credentials", status=401)
        if m.status != "active":
            return error_response("account not active", status=401)
        if not verify_password(password, m.password_hash):
            logger.info("login failed email=%s phone=%s", m.email, m.phone)
            return error_response("invalid credentials", status=401)
        raw = _issue_token(m)
        logger.info("login ok email=%s phone=%s id_number=%s", m.email, m.phone, m.id_number)
        return Response({"token": raw, "member_id": m.id, "email": m.email, "expires_in": 3600}, status=200)


class LogoutView(APIView):
    def post(self, request):
        # Initial: logout does not actually revoke the token.
        return Response({"detail": "logged out"}, status=200)


class MeView(APIView):
    def get(self, request):
        return Response(_member_row(request.user), status=200)


class ExportMeView(APIView):
    def get(self, request):
        m = request.user
        return Response({
            "profile": {"id": m.id, "email": m.email, "nickname": m.nickname},
            "content": {"posts_count": m.posts.count()},
        }, status=200)


class DeleteMeView(APIView):
    def post(self, request):
        m = request.user
        m.status = "inactive"
        m.save(update_fields=["status"])
        return Response({"detail": "account deactivated"}, status=200)


class ChangePasswordView(APIView):
    def post(self, request):
        m = request.user
        data = json_body(request)
        old = str(data.get("old_password", ""))
        new = str(data.get("new_password", ""))
        if not verify_password(old, m.password_hash):
            return error_response("old password incorrect", status=400)
        if len(new) < 8:
            return error_response("new password too short", status=400)
        m.password_hash = hash_password(new)
        m.save(update_fields=["password_hash"])
        return Response({"detail": "password changed"}, status=200)


class AvatarUploadView(APIView):
    def post(self, request):
        up = request.FILES.get("file")
        if up is None:
            return error_response("missing file", status=400)
        folder = str(request.data.get("folder", "uploads")).strip() or "uploads"
        media_root = os.environ.get("NEST_MEDIA_ROOT", "")
        if not media_root:
            from django.conf import settings
            media_root = str(settings.MEDIA_ROOT)
        dest_dir = os.path.join(media_root, folder)
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, up.name)
        size = 0
        with open(dest, "wb") as fh:
            for chunk in up.chunks():
                fh.write(chunk)
                size += len(chunk)
        m = request.user
        m.avatar_key = up.name
        m.save(update_fields=["avatar_key"])
        return Response({"file_uuid": up.name, "original_name": up.name, "size_bytes": size}, status=201)


class MemberDetailView(APIView):
    def get(self, request, mid):
        try:
            m = Member.objects.get(id=mid)
        except Member.DoesNotExist:
            return error_response("not found", status=404)
        return Response({
            "id": m.id,
            "nickname": m.nickname,
            "bio": m.bio,
            "avatar_key": m.avatar_key,
            "phone": m.phone,
            "id_number": m.id_number,
            "created_at": iso(m.created_at),
        }, status=200)


class AdminMembersView(APIView):
    def get(self, request):
        if request.headers.get("X-Admin") != "1":
            return error_response("forbidden", status=403)
        page = max(1, int(request.query_params.get("page", 1) or 1))
        page_size = 20
        qs = Member.objects.order_by("id")
        total = qs.count()
        rows = qs[(page - 1) * page_size:page * page_size]
        return Response({
            "count": total, "page": page, "page_size": page_size,
            "results": [_member_row(m) for m in rows],
        }, status=200)


class AdminSuspendView(APIView):
    def post(self, request, mid):
        if request.headers.get("X-Admin") != "1":
            return error_response("forbidden", status=403)
        try:
            m = Member.objects.get(id=mid)
        except Member.DoesNotExist:
            return error_response("not found", status=404)
        m.status = "suspended"
        m.save(update_fields=["status"])
        return Response({"id": m.id, "status": m.status}, status=200)


# ------------------------------------------------------------------ cookie pages

def member_profile_page(request, mid):
    try:
        m = Member.objects.get(id=mid)
    except Member.DoesNotExist:
        return JsonResponse({"detail": "not found"}, status=404)
    posts = m.posts.filter(status="published").order_by("-created_at")[:20]
    return render(request, "members/detail.html", {"member": m, "posts": posts})


@csrf_exempt
def account_password_view(request):
    return render(request, "account/password.html", {})


def account_login_view(request):
    return render(request, "account/login.html", {})
