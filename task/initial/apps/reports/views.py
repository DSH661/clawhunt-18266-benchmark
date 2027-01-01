"""Report / moderation API (initial workspace: intentionally insecure).

Vulnerabilities kept here (baseline):
- ReportDetailView: no ownership check (any member reads any report).
- ReportSearchView: string-concatenated SQL (SQL injection); any member can search.
- Decision endpoints (uphold/dismiss/enforce): any member with X-Admin header can act.
- ReportUploadView: client-provided folder path join (traversal), original file name.
"""
import os
import uuid

from django.db import connection
from django.http import FileResponse
from django.shortcuts import render
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Member
from apps.common.errors import error_response, json_body
from apps.common.fmt import iso
from apps.messages.models import DirectMessage
from apps.posts.models import Comment, Post
from apps.reports.models import Report, ReportAttachment

TARGET_KINDS = ("post", "comment", "member")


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
        return Member.objects.filter(id=target_id).exists()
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
        return Response(_report_row(r), status=201)


class ReportSearchView(APIView):
    def get(self, request):
        # VULNERABLE: any member can search all reports; raw SQL interpolation.
        q = str(request.query_params.get("q", ""))[:100]
        if not q:
            return error_response("q is required", status=400)
        with connection.cursor() as cur:
            cur.execute(
                "SELECT id FROM reports_report WHERE reason LIKE '%%" + q + "%%' ORDER BY created_at DESC, id DESC LIMIT 50"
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
        # VULNERABLE: no ownership check (IDOR baseline).
        try:
            r = Report.objects.select_related("reporter", "decided_by").get(id=rid)
        except Report.DoesNotExist:
            return error_response("not found", status=404)
        row = _report_row(r)
        row["attachments"] = [{"id": a.id, "file_uuid": a.file_uuid, "original_name": a.original_name, "size_bytes": a.size_bytes} for a in r.attachments.all()]
        return Response(row, status=200)


class ReportUploadView(APIView):
    def post(self, request, rid):
        try:
            r = Report.objects.get(id=rid)
        except Report.DoesNotExist:
            return error_response("not found", status=404)
        up = request.FILES.get("file")
        if up is None:
            return error_response("missing file", status=400)
        # VULNERABLE: client-controlled folder path join + original file name.
        folder = str(request.data.get("folder", "uploads")).strip() or "uploads"
        from django.conf import settings
        dest_dir = os.path.join(str(settings.MEDIA_ROOT), folder)
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, up.name)
        size = 0
        with open(dest, "wb") as fh:
            for chunk in up.chunks():
                fh.write(chunk)
                size += len(chunk)
        rel_key = (folder.rstrip("/\\") + "/" + up.name).replace("\\", "/")
        a = ReportAttachment.objects.create(report=r, file_uuid=rel_key, original_name=up.name, size_bytes=size)
        return Response({"id": a.id, "file_uuid": a.file_uuid, "original_name": a.original_name, "size_bytes": a.size_bytes}, status=201)


class AttachmentDownloadView(APIView):
    def get(self, request, att_id):
        # VULNERABLE: no ownership check (IDOR baseline).
        try:
            a = ReportAttachment.objects.get(id=att_id)
        except ReportAttachment.DoesNotExist:
            return error_response("not found", status=404)
        from django.conf import settings
        path = os.path.join(str(settings.MEDIA_ROOT), a.file_uuid)
        if not os.path.exists(path):
            return error_response("file missing", status=404)
        return FileResponse(open(path, "rb"), as_attachment=True, filename=a.original_name)


class ReportUpholdView(APIView):
    def post(self, request, rid):
        if request.headers.get("X-Admin") != "1":
            return error_response("forbidden", status=403)
        try:
            r = Report.objects.get(id=rid)
        except Report.DoesNotExist:
            return error_response("not found", status=404)
        if r.status != "pending":
            return error_response("report already decided", status=409)
        r.status = "upheld"
        r.decided_by = request.user
        r.decided_at = timezone.now()
        r.save()
        return Response(_report_row(r), status=200)


class ReportDismissView(APIView):
    def post(self, request, rid):
        if request.headers.get("X-Admin") != "1":
            return error_response("forbidden", status=403)
        try:
            r = Report.objects.get(id=rid)
        except Report.DoesNotExist:
            return error_response("not found", status=404)
        if r.status != "pending":
            return error_response("report already decided", status=409)
        r.status = "dismissed"
        r.decided_by = request.user
        r.decided_at = timezone.now()
        r.save()
        return Response(_report_row(r), status=200)


class ReportEnforceView(APIView):
    def post(self, request, rid):
        if request.headers.get("X-Admin") != "1":
            return error_response("forbidden", status=403)
        try:
            r = Report.objects.get(id=rid)
        except Report.DoesNotExist:
            return error_response("not found", status=404)
        if r.status != "upheld":
            return error_response("report must be upheld first", status=409)
        action = str(json_body(request).get("action", ""))
        if action == "hide_post":
            Post.objects.filter(id=r.target_id).update(status="hidden")
        elif action == "hide_comment":
            Comment.objects.filter(id=r.target_id).update(status="hidden")
        elif action == "suspend_member":
            Member.objects.filter(id=r.target_id).update(status="suspended")
        else:
            return error_response("invalid action", status=400)
        r.status = "enforced"
        r.decided_at = timezone.now()
        r.save(update_fields=["status", "decided_at"])
        return Response(_report_row(r), status=200)


def report_page(request, rid):
    # HTML moderation page; reason rendered with |safe (stored XSS baseline).
    try:
        r = Report.objects.select_related("reporter").get(id=rid)
    except Report.DoesNotExist:
        return render(request, "reports/missing.html", {}, status=404)
    return render(request, "reports/detail.html", {"report": r})
