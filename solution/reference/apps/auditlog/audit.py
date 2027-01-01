"""Append-only, tamper-evident audit chain (hardened reference).

Canonical chain rule (documented in task/TASK.md, re-implemented independently by the verifier):

    prev_hash   = "0" * 64 for the first entry, otherwise the previous entry's entry_hash
    payload     = prev_hash + "|" + ts + "|" + actor + "|" + action + "|" + object_type + "|" + object_id + "|" + detail
    ts          = UTC timestamp formatted "%Y-%m-%dT%H:%M:%S.%fZ"
    actor       = decimal actor id, or "-" when actor_id is NULL
    detail      = the exact JSON text stored in the detail column
    entry_hash  = sha256(payload.encode("utf-8")).hexdigest()

Rows are inserted only; a database trigger rejects UPDATE and DELETE on audit_log.
"""
import hashlib
import json
from datetime import timezone as dt_timezone

from django.db import connection, transaction
from django.utils import timezone

from apps.auditlog.models import AuditLog

GENESIS = "0" * 64
CHAIN_LOCK_KEY = 7719201


def canonical_ts(dt) -> str:
    if dt.tzinfo is not None:
        dt = dt.astimezone(dt_timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def canonical_payload(prev_hash, ts, actor_id, action, object_type, object_id, detail) -> str:
    actor = "-" if actor_id is None else str(actor_id)
    return "|".join([prev_hash, canonical_ts(ts), actor, str(action), str(object_type), str(object_id or ""), str(detail or "{}")])


def compute_hash(prev_hash, ts, actor_id, action, object_type, object_id, detail) -> str:
    return hashlib.sha256(canonical_payload(prev_hash, ts, actor_id, action, object_type, object_id, detail).encode("utf-8")).hexdigest()


def append(actor_id, action, object_type="", object_id="", detail=None):
    """Append one audit entry atomically (serialized by a transaction advisory lock)."""
    detail_text = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", [CHAIN_LOCK_KEY])
        last = AuditLog.objects.order_by("-id").only("entry_hash").first()
        prev = last.entry_hash if (last is not None and last.entry_hash) else GENESIS
        ts = timezone.now()
        entry_hash = compute_hash(prev, ts, actor_id, action, object_type, object_id, detail_text)
        return AuditLog.objects.create(
            ts=ts, actor_id=actor_id, action=action, object_type=object_type, object_id=str(object_id or ""),
            detail=detail_text, prev_hash=prev, entry_hash=entry_hash,
        )


def verify_chain() -> dict:
    """Recompute the full chain; return {ok, count, head[, broken_at]}."""
    prev = GENESIS
    head = GENESIS
    count = 0
    for row in AuditLog.objects.order_by("id").iterator(chunk_size=500):
        expect = compute_hash(prev, row.ts, row.actor_id, row.action, row.object_type, row.object_id, row.detail)
        if row.prev_hash != prev or row.entry_hash != expect:
            return {"ok": False, "count": count, "head": head, "broken_at": row.id}
        prev = row.entry_hash
        head = row.entry_hash
        count += 1
    return {"ok": True, "count": count, "head": head}
