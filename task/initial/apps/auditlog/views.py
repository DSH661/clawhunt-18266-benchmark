"""Audit log management endpoints (initial workspace: rows are editable)."""
import json

from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auditlog.models import AuditLog
from apps.common.permissions import is_admin


class AdminAuditEntryView(APIView):
    def patch(self, request, aid):
        if not is_admin(request):
            return Response({"detail": "admin only"}, status=403)
        row = AuditLog.objects.filter(id=aid).first()
        if row is None:
            return Response({"detail": "not found"}, status=404)
        data = request.data if isinstance(request.data, dict) else {}
        if "detail" in data:
            row.detail = str(data["detail"])
            row.save(update_fields=["detail"])
        return Response({"id": row.id, "detail": row.detail})

    def delete(self, request, aid):
        if not is_admin(request):
            return Response({"detail": "admin only"}, status=403)
        row = AuditLog.objects.filter(id=aid).first()
        if row is None:
            return Response({"detail": "not found"}, status=404)
        row.delete()
        return Response({"deleted": True})


class AdminAuditVerifyView(APIView):
    def get(self, request):
        return Response({"detail": "not found"}, status=404)
