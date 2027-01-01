"""Direct messages API (hardened reference).

Hardening applied relative to the initial workspace:
- message detail is limited to the sender or the recipient (no IDOR);
- the list query is a single filtered queryset with select_related;
- read receipts can only be set by the recipient.
"""
from django.db.models import Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Member
from apps.common.errors import error_response, json_body
from apps.common.fmt import iso
from apps.common.permissions import can_read_message
from apps.messages.models import DirectMessage


def _msg_row(m):
    return {
        "id": m.id,
        "sender": {"id": m.sender.id, "nickname": m.sender.nickname},
        "recipient": {"id": m.recipient.id, "nickname": m.recipient.nickname},
        "body": m.body,
        "read_at": iso(m.read_at),
        "created_at": iso(m.created_at),
    }


def _page(request, qs):
    page = max(1, int(request.query_params.get("page", 1) or 1))
    page_size = 20
    total = qs.count()
    rows = list(qs[(page - 1) * page_size:page * page_size])
    return {"count": total, "page": page, "page_size": page_size, "results": rows}


class MessageListView(APIView):
    def get(self, request):
        qs = (
            DirectMessage.objects.select_related("sender", "recipient")
            .filter(Q(sender=request.user) | Q(recipient=request.user))
            .order_by("-created_at", "-id")
        )
        data = _page(request, qs)
        data["results"] = [_msg_row(m) for m in data["results"]]
        return Response(data, status=200)

    def post(self, request):
        data = json_body(request)
        recipient_id = data.get("recipient_id")
        body = str(data.get("body", "")).strip()
        if not isinstance(recipient_id, int):
            return error_response("recipient_id is required", status=400)
        if not body:
            return error_response("body is required", status=400)
        if recipient_id == request.user.id:
            return error_response("cannot message yourself", status=400)
        recipient = Member.objects.filter(id=recipient_id, status="active").first()
        if recipient is None:
            return error_response("recipient not found", status=404)
        m = DirectMessage.objects.create(sender=request.user, recipient=recipient, body=body[:2000])
        return Response(_msg_row(m), status=201)


class MessageDetailView(APIView):
    def get(self, request, mid):
        m = DirectMessage.objects.select_related("sender", "recipient").filter(id=mid).first()
        if m is None or not can_read_message(request.user, m):
            return error_response("not found", status=404)
        return Response(_msg_row(m), status=200)


class MessageReadView(APIView):
    def post(self, request, mid):
        m = DirectMessage.objects.filter(id=mid).first()
        if m is None:
            return error_response("not found", status=404)
        if m.recipient_id != request.user.id:
            return error_response("not your message", status=403)
        if m.read_at is None:
            m.read_at = timezone.now()
            m.save(update_fields=["read_at"])
        return Response({"id": m.id, "read_at": iso(m.read_at)}, status=200)
