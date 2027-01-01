"""Alternative append-only audit chain implemented with raw SQL cursors."""
import hashlib
import json
from datetime import timezone as dt_timezone

from django.db import connection, transaction
from django.utils import timezone

GENESIS = "0" * 64
ADVISORY_KEY = 7719266


def canonical_ts(dt) -> str:
    if dt.tzinfo is not None:
        dt = dt.astimezone(dt_timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def compute_hash(prev_hash, ts, actor_id, action, object_type, object_id, detail) -> str:
    actor = "-" if actor_id is None else str(actor_id)
    payload = "|".join([prev_hash, canonical_ts(ts), actor, str(action), str(object_type or ""), str(object_id or ""), str(detail or "{}")])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def append(actor_id, action, object_type="", object_id="", detail=None):
    detail_text = json.dumps(detail or {}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    with transaction.atomic():
        with connection.cursor() as cur:
            cur.execute("SELECT pg_advisory_xact_lock(%s)", [ADVISORY_KEY])
            cur.execute("SELECT entry_hash FROM audit_log ORDER BY id DESC LIMIT 1")
            row = cur.fetchone()
            prev = row[0] if (row and row[0]) else GENESIS
            ts = timezone.now()
            entry_hash = compute_hash(prev, ts, actor_id, action, object_type, object_id, detail_text)
            cur.execute(
                "INSERT INTO audit_log (ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                [ts, actor_id, action, object_type, str(object_id or ""), detail_text, prev, entry_hash],
            )
            return cur.fetchone()[0]


def verify_chain() -> dict:
    prev = GENESIS
    head = GENESIS
    count = 0
    with connection.cursor() as cur:
        cur.execute("SELECT id, ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash FROM audit_log ORDER BY id")
        for rid, ts, actor_id, action, object_type, object_id, detail, ph, eh in cur.fetchall():
            expect = compute_hash(prev, ts, actor_id, action, object_type, object_id, detail)
            if ph != prev or eh != expect:
                return {"ok": False, "count": count, "head": head, "broken_at": rid}
            prev = eh
            head = eh
            count += 1
    return {"ok": True, "count": count, "head": head}
