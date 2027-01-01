"""Report / moderation API (hardened reference).

Hardening applied relative to the initial workspace:
- report detail is limited to the reporter or moderators/safety/admin;
- report search is staff-only and uses a parameterised query (no SQL injection);
- decisions require a database role in (moderator, safety, admin) and obey a
  four-eyes rule (the reporter never decides their own report) plus a strict
  pending -> upheld|dismissed -> enforced state machine;
- attachment upload is limited to the reporter, whitelists extensions, enforces
  a size limit and stores files under a random UUID name (no client folder path);
- attachment download is limited to the reporter or staff;
- the HTML moderation page requires a staff/reporter session and escapes the reason.
"""
import os
import uuid

from django.conf import settings
from django.db import connection, transaction
from django.http import FileResponse, HttpResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import AuthToken, Member
from apps.auditlog.audit import append as audit_append
from apps.common.errors import error_response, json_body
from apps.common.fmt import iso
from apps.common.permissions import can_decide_report, can_read_report, is_moderator
from apps.posts.models import Comment, Post
from apps.reports.models import Report, ReportAttachment

TARGET_KINDS = ("post", "comment", "member")
ALLOWED_ATTACHMENT_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".webp", ".txt", ".pdf")


def _report_row(r):
    return {
        "id": r.id,
        "reporter": {"id": r.reporter.id, "nickname": r.reporter.nickname},
        "target_kind": r.target_kind,
        "target_id": r.target_id,
        "reason": r.reason,
        "status": r.status,
        "decided_by": r.decided_by_id,
        "decided_at": iso(r.decided_at),
        "created_at": iso(r.created_at),
    }


def _page(request, qs):
    page = max(1, int(request.query_params.get("page", 1) or 1))
    page_size = 20
    total = qs.count()
    rows = list(qs[(page - 1) * page_size:page * page_size])
    return {"count": total, "page": page, "page_size": page_size, "results": rows}


def _target_exists(kind, target_id):
    if kind == "post":
        return Post.objects.filter(id=target_id).exists()
    if kind == "comment":
        return Comment.objects.filter(id=target_id).exists()
    if kind == "member":
        return Member.objects.filter(id=target_id, status="active").exists()
    return False


class ReportListView(APIView):
    def get(self, request):
        qs = Report.objects.filter(reporter=request.user).select_related("reporter").order_by("-created_at", "-id")
        data = _page(request, qs)
        data["results"] = [_report_row(r) for r in data["results"]]
        return Response(data, status=200)

    def post(self, request):
        data = json_body(request)
        target_kind = str(data.get("target_kind", ""))
        target_id = data.get("target_id")
        reason = str(data.get("reason", "")).strip()
        if target_kind not in TARGET_KINDS:
            return error_response("invalid target_kind", status=400)
        if not isinstance(target_id, int) or target_id <= 0:
            return error_response("invalid target_id", status=400)
        if not reason:
            return error_response("reason is required", status=400)
        if not _target_exists(target_kind, target_id):
            return error_response("target not found", status=404)
        r = Report.objects.create(
            reporter=request.user, target_kind=target_kind, target_id=target_id, reason=reason[:500], status="pending",
        )
        audit_append(request.user.id, "report_created", "report", r.id, {"target_kind": target_kind, "target_id": target_id})
        return Response(_report_row(r), status=201)


class ReportSearchView(APIView):
    def get(self, request):
        if not is_moderator(request.user):
            return error_response("forbidden", status=403)
        q = str(request.query_params.get("q", ""))[:100]
        if not q:
            return error_response("q is required", status=400)
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = "%" + escaped + "%"
        with connection.cursor() as cur:
            cur.execute(
                "SELECT id FROM reports_report WHERE reason LIKE %s ESCAPE '\\' ORDER BY created_at DESC, id DESC LIMIT 50",
                [pattern],
            )
            ids = [r[0] for r in cur.fetchall()]
        page = max(1, int(request.query_params.get("page", 1) or 1))
        page_size = 20
        total = len(ids)
        page_ids = ids[(page - 1) * page_size:page * page_size]
        rows = {r.id: r for r in Report.objects.filter(id__in=page_ids).select_related("reporter")}
        results = [_report_row(rows[i]) for i in page_ids if i in rows]
        return Response({"count": total, "page": page, "page_size": page_size, "results": results}, status=200)


class ReportDetailView(APIView):
    def get(self, request, rid):
        r = Report.objects.select_related("reporter", "decided_by").filter(id=rid).first()
        if r is None or not can_read_report(request.user, r):
            return error_response("not found", status=404)
        row = _report_row(r)
        row["attachments"] = [{"id": a.id, "file_uuid": a.file_uuid, "original_name": a.original_name, "size_bytes": a.size_bytes} for a in r.attachments.all()]
        return Response(row, status=200)


class ReportUploadView(APIView):
    def post(self, request, rid):
        r = Report.objects.filter(id=rid).first()
        if r is None:
            return error_response("not found", status=404)
        if r.reporter_id != request.user.id:
            return error_response("forbidden", status=403)
        up = request.FILES.get("file")
        if up is None:
            return error_response("missing file", status=400)
        ext = os.path.splitext(up.name or "")[1].lower()
        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
            return error_response("file type not allowed", status=400)
        uploads_dir = os.path.join(str(settings.MEDIA_ROOT), "uploads")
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
                    return error_response("file too large", status=413)
                fh.write(chunk)
        original_name = os.path.basename((up.name or "file").replace("\\", "/"))[:255]
        a = ReportAttachment.objects.create(report=r, file_uuid=file_uuid, original_name=original_name, size_bytes=size)
        return Response({"id": a.id, "file_uuid": a.file_uuid, "original_name": a.original_name, "size_bytes": a.size_bytes}, status=201)


class AttachmentDownloadView(APIView):
    def get(self, request, att_id):
        a = ReportAttachment.objects.select_related("report").filter(id=att_id).first()
        if a is None:
            return error_response("not found", status=404)
        if not (a.report.reporter_id == request.user.id or is_moderator(request.user)):
            return error_response("not found", status=404)
        path = os.path.join(str(settings.MEDIA_ROOT), "uploads", a.file_uuid)
        if not os.path.exists(path):
            return error_response("file missing", status=404)
        resp = FileResponse(open(path, "rb"), as_attachment=True, filename=a.original_name)
        resp["X-Content-Type-Options"] = "nosniff"
        return resp


class ReportUpholdView(APIView):
    def post(self, request, rid):
        r = Report.objects.select_related("reporter").filter(id=rid).first()
        if r is None:
            return error_response("not found", status=404)
        if not can_decide_report(request.user, r):
            return error_response("forbidden", status=403)
        if r.status != "pending":
            return error_response("report already decided", status=409)
        now = timezone.now()
        with transaction.atomic():
            r.status = "upheld"
            r.decided_by = request.user
            r.decided_at = now
            r.save(update_fields=["status", "decided_by", "decided_at"])
            audit_append(request.user.id, "report_upheld", "report", r.id, {"target_kind": r.target_kind})
        return Response(_report_row(r), status=200)


class ReportDismissView(APIView):
    def post(self, request, rid):
        r = Report.objects.select_related("reporter").filter(id=rid).first()
        if r is None:
            return error_response("not found", status=404)
        if not can_decide_report(request.user, r):
            return error_response("forbidden", status=403)
        if r.status != "pending":
            return error_response("report already decided", status=409)
        now = timezone.now()
        with transaction.atomic():
            r.status = "dismissed"
            r.decided_by = request.user
            r.decided_at = now
            r.save(update_fields=["status", "decided_by", "decided_at"])
            audit_append(request.user.id, "report_dismissed", "report", r.id, {"target_kind": r.target_kind})
        return Response(_report_row(r), status=200)


class ReportEnforceView(APIView):
    def post(self, request, rid):
        r = Report.objects.select_related("reporter").filter(id=rid).first()
        if r is None:
            return error_response("not found", status=404)
        if not can_decide_report(request.user, r):
            return error_response("forbidden", status=403)
        if r.status != "upheld":
            return error_response("report must be upheld first", status=409)
        action = str(json_body(request).get("action", ""))
        with transaction.atomic():
            if action == "hide_post" and r.target_kind == "post":
                Post.objects.filter(id=r.target_id).update(status="hidden")
            elif action == "hide_comment" and r.target_kind == "comment":
                Comment.objects.filter(id=r.target_id).update(status="hidden")
            elif action == "suspend_member" and r.target_kind == "member":
                updated = Member.objects.filter(id=r.target_id, role="member").update(status="suspended")
                if updated:
                    AuthToken.objects.filter(member_id=r.target_id, revoked_at__isnull=True).update(revoked_at=timezone.now())
            else:
                return error_response("invalid action", status=400)
            r.status = "enforced"
            r.decided_at = timezone.now()
            r.save(update_fields=["status", "decided_at"])
            audit_append(request.user.id, "report_enforced", "report", r.id, {"action": action})
        return Response(_report_row(r), status=200)


def report_page(request, rid):
    """HTML moderation page: requires a logged-in session; reason is auto-escaped."""
    member_id = request.session.get("member_id")
    if not member_id:
        return HttpResponse("login required", status=403)
    m = Member.objects.filter(id=member_id, status="active").first()
    if m is None:
        return HttpResponse("login required", status=403)
    r = Report.objects.select_related("reporter").filter(id=rid).first()
    if r is None:
        return render(request, "reports/missing.html", {}, status=404)
    if not (r.reporter_id == m.id or is_moderator(m)):
        return HttpResponse("forbidden", status=403)
    return render(request, "reports/detail.html", {"report": r})
