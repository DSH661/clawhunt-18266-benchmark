"""Audit log endpoints (hardened reference): append-only rows, admin-only chain verification."""
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.auditlog.audit import verify_chain
from apps.common.permissions import is_admin


class AdminAuditEntryView(APIView):
    """Audit rows are append-only: updates and deletes are never allowed (405)."""

    def patch(self, request, aid):
        return Response({"detail": "audit log is append-only"}, status=405)

    def put(self, request, aid):
        return Response({"detail": "audit log is append-only"}, status=405)

    def delete(self, request, aid):
        return Response({"detail": "audit log is append-only"}, status=405)


class AdminAuditVerifyView(APIView):
    def get(self, request):
        if not is_admin(request.user):
            return Response({"detail": "admin only"}, status=403)
        return Response(verify_chain())
