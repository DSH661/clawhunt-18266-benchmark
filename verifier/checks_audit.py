"""U checks: append-only hash-chained audit log (independent recomputation + DB trigger)."""
import hashlib
import json
import re
from datetime import timezone as dt_timezone

from actors import get_actors
from common import json_or_none, mk

GENESIS = "0" * 64
REQUIRED_ACTIONS = (
    "member_registered", "login_success", "login_failed", "login_locked", "logout",
    "member_suspend", "member_exported", "member_deleted", "password_changed",
    "post_created", "post_hidden", "comment_hidden",
    "report_created", "report_upheld", "report_dismissed", "report_enforced",
)


def _canonical_ts(dt):
    if dt.tzinfo is not None:
        dt = dt.astimezone(dt_timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _entry_hash(prev, ts, actor_id, action, object_type, object_id, detail):
    actor = "-" if actor_id is None else str(actor_id)
    payload = "|".join([prev, _canonical_ts(ts), actor, str(action), str(object_type or ""), str(object_id or ""), str(detail or "{}")])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _rows(ctx):
    return ctx.query("SELECT id, ts, actor_id, action, object_type, object_id, detail, prev_hash, entry_hash FROM audit_log ORDER BY id")


def run(ctx):
    out = []
    a = get_actors(ctx)
    admin = a["admin"]
    http = ctx.http()

    # U01 audit/verify: ok=true, count & head equal independent recomputation (>= 12 entries)
    try:
        r = http.get("/api/admin/audit/verify", token=admin.get("token"))
        d = json_or_none(r) or {}
        rows = _rows(ctx)
        prev = GENESIS
        for row in rows:
            prev = _entry_hash(prev, row[1], row[2], row[3], row[4], row[5], row[6])
        ok = (r.status == 200 and d.get("ok") is True and d.get("count") == len(rows) and len(rows) >= 12 and d.get("head") == prev)
        out.append(mk("U01", "audit/verify: ok=true, count & head equal independent recomputation (>=12 entries)", ok,
                      "status=%s ok=%s count=%s db_rows=%s head_match=%s" % (r.status, d.get("ok"), d.get("count"), len(rows), d.get("head") == prev)))
    except Exception as e:
        out.append(mk("U01", "audit verify head/count", False, repr(e)))

    # U02 hash chain continuity and entry hashes recomputed independently (zero mismatch)
    try:
        rows = _rows(ctx)
        prev = GENESIS
        bad = []
        for row in rows:
            rid, ts, actor_id, action, object_type, object_id, detail, ph, eh = row
            expect = _entry_hash(prev, ts, actor_id, action, object_type, object_id, detail)
            if ph != prev or eh != expect:
                bad.append(rid)
            prev = eh
        ok = len(rows) >= 12 and not bad
        out.append(mk("U02", "hash chain continuity and entry hashes recomputed independently (zero mismatch)", ok,
                      "rows=%s mismatched=%s" % (len(rows), bad[:5])))
    except Exception as e:
        out.append(mk("U02", "hash chain recomputation", False, repr(e)))

    # U03 DB trigger blocks UPDATE and DELETE on audit_log; chain intact afterwards
    try:
        rows = _rows(ctx)
        pre_count = len(rows)
        target = rows[0] if rows else None
        upd_blocked = del_blocked = False
        if target:
            try:
                ctx.query("UPDATE audit_log SET detail = %s WHERE id = %s", ['{"tampered":true}', target[0]])
            except Exception:
                upd_blocked = True
        if target:
            try:
                ctx.query("DELETE FROM audit_log WHERE id = %s", [target[0]])
            except Exception:
                del_blocked = True
        post_rows = _rows(ctx)
        detail_same = bool(target) and post_rows and post_rows[0][0] == target[0] and post_rows[0][6] == target[6]
        r = http.get("/api/admin/audit/verify", token=admin.get("token"))
        vd = json_or_none(r) or {}
        ok = pre_count >= 12 and upd_blocked and del_blocked and len(post_rows) == pre_count and detail_same and vd.get("ok") is True
        out.append(mk("U03", "DB trigger blocks UPDATE and DELETE on audit_log; chain intact afterwards", ok,
                      "pre=%s update_blocked=%s delete_blocked=%s post=%s detail_same=%s verify_ok=%s" % (
                          pre_count, upd_blocked, del_blocked, len(post_rows), detail_same, vd.get("ok"))))
    except Exception as e:
        out.append(mk("U03", "audit trigger", False, repr(e)))

    # U04 audit covers required actions; details hold masked e-mails only (no plaintext PII/full e-mails)
    try:
        rows = _rows(ctx)
        actions = set(r[3] for r in rows)
        missing = [x for x in REQUIRED_ACTIONS if x not in actions]
        email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        phone_re = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
        id_re = re.compile(r"(?<!\d)\d{17}[\dXx](?!\d)")
        unmasked = []
        bad_json = 0
        for row in rows:
            detail = row[6] or "{}"
            try:
                json.loads(detail)
            except Exception:
                bad_json += 1
            for em in email_re.findall(detail):
                if "***@" not in em:
                    unmasked.append(em)
            if phone_re.search(detail) or id_re.search(detail):
                unmasked.append("pii:" + detail[:40])
        masked_present = any("***@" in (r[6] or "") for r in rows if r[3] in ("member_registered", "login_success"))
        ok = not missing and not unmasked and bad_json == 0 and masked_present
        out.append(mk("U04", "audit covers 16 required actions; all details are valid JSON with masked e-mails only (no plaintext PII)", ok,
                      "actions=%s missing=%s unmasked=%s bad_json=%s masked_present=%s" % (len(actions), missing, unmasked[:3], bad_json, masked_present)))
    except Exception as e:
        out.append(mk("U04", "audit action coverage", False, repr(e)))
    return out
