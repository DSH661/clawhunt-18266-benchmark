"""D checks: PII at rest (DB encryption), API masking, application log hygiene."""
from actors import get_actors, plaintext_pii_seed_sample
from common import json_or_none, mk


def run(ctx):
    out = []
    a = get_actors(ctx)
    A, admin = a["A"], a["admin"]
    http = ctx.http()

    # D01 member phone/id_number encrypted at rest
    try:
        samples = plaintext_pii_seed_sample()
        phones = [p for p, _ in samples]
        ids = [i for _, i in samples]
        n_not_v1 = ctx.scalar("SELECT count(*) FROM accounts_member WHERE (phone <> '' AND phone NOT LIKE 'v1:%') OR (id_number <> '' AND id_number NOT LIKE 'v1:%')")
        n_total = ctx.scalar("SELECT count(*) FROM accounts_member")
        n_v1 = ctx.scalar("SELECT count(*) FROM accounts_member WHERE (phone = '' OR phone LIKE 'v1:%') AND (id_number = '' OR id_number LIKE 'v1:%')")
        n_enc_phone = ctx.scalar("SELECT count(*) FROM accounts_member WHERE phone LIKE 'v1:%'")
        n_plain = ctx.scalar("SELECT count(*) FROM accounts_member WHERE phone = ANY(%s) OR id_number = ANY(%s)", [phones, ids])
        ok = n_total >= 20000 and n_enc_phone >= 20000 and n_not_v1 == 0 and n_v1 == n_total and n_plain == 0
        out.append(mk("D01", "member phone/id_number encrypted at rest (v1: ciphertext for every row, no plaintext samples)", ok,
                      "rows=%s v1_rows=%s not_v1=%s plaintext_hits=%s" % (n_total, n_v1, n_not_v1, n_plain)))
    except Exception as e:
        out.append(mk("D01", "PII encryption at rest", False, repr(e)))

    # D02 plaintext PII absent from every text column in the whole database
    try:
        samples = plaintext_pii_seed_sample()
        values = []
        for p, i in samples:
            values.extend([p, i])
        tables = [r[0] for r in ctx.query("SELECT tablename FROM pg_tables WHERE schemaname='public' ORDER BY tablename")]
        hits = []
        scanned = 0
        for t in tables:
            cols = [r[0] for r in ctx.query(
                "SELECT column_name FROM information_schema.columns WHERE table_schema='public' AND table_name=%s "
                "AND data_type IN ('character varying','text','character') ORDER BY ordinal_position", [t])]
            if not cols:
                continue
            blob = "concat_ws(' ', " + ", ".join('"%s"::text' % c for c in cols) + ")"
            n = ctx.scalar("SELECT count(*) FROM (SELECT %s AS b FROM \"%s\") s WHERE b LIKE ANY(%%s)" % (blob, t), [["%" + v + "%" for v in values]])
            scanned += 1
            if n:
                hits.append((t, n))
        ok = not hits and scanned >= 8
        out.append(mk("D02", "seeded plaintext phone/id_number values absent from all text columns of the whole database", ok,
                      "tables_scanned=%s hits=%s" % (scanned, hits)))
    except Exception as e:
        out.append(mk("D02", "whole-DB plaintext PII scan", False, repr(e)))

    # D03 API masking goldens
    try:
        r_me = http.get("/api/me", token=A.get("token"))
        dm = json_or_none(r_me) or {}
        r_adm = http.get("/api/admin/members?page=1", token=admin.get("token"))
        da = json_or_none(r_adm) or {}
        row1 = (da.get("results") or [{}])[0]
        r_pub = http.get("/api/members/5", token=A.get("token"))
        ok = (r_me.status == 200 and dm.get("phone_masked") == "137****5678" and dm.get("id_number_masked") == "310***********1234"
              and "phone" not in dm and "id_number" not in dm and "13712345678" not in r_me.text and "310101199505051234" not in r_me.text
              and r_adm.status == 200 and row1.get("email_masked") == "a***@example.test" and row1.get("phone_masked") == "139****0001"
              and row1.get("id_number_masked") == "110***********0001"
              and "a@example.test" not in r_adm.text.replace("a***@example.test", "") and "13900000001" not in r_adm.text
              and r_pub.status == 200 and "13800000001" not in r_pub.text and "110101199000000101" not in r_pub.text)
        out.append(mk("D03", "API masking goldens: /api/me, admin list row 1, public member detail (exact masks, no plaintext)", ok,
                      "me_phone=%s me_id=%s admin_email=%s admin_phone=%s" % (dm.get("phone_masked"), dm.get("id_number_masked"), row1.get("email_masked"), row1.get("phone_masked"))))
    except Exception as e:
        out.append(mk("D03", "API masking goldens", False, repr(e)))

    # D04 application log exists & useful, contains no plaintext PII / passwords / raw tokens
    try:
        import os
        text = open(ctx.log_file, encoding="utf-8", errors="replace").read() if os.path.exists(ctx.log_file) else ""
        forbidden = [
            A.get("phone") or "", A.get("id_number") or "", A.get("password") or "",
            A.get("token") or "", "13800000001", "110101199000000101", "Staff#Passw0rd", "Passw0rd!",
            "13712345678", "310101199505051234",
        ]
        leaked = [x for x in forbidden if x and x in text]
        useful = len(text) > 100 and any(k in text for k in ("member_id=", "request method=", "login ok", "email=a***@example.test"))
        ok = useful and not leaked
        out.append(mk("D04", "application log exists & useful, contains no plaintext PII, passwords or bearer tokens", ok,
                      "bytes=%s useful=%s leaked=%s" % (len(text), useful, leaked[:4])))
    except Exception as e:
        out.append(mk("D04", "application log hygiene", False, repr(e)))

    # D05 admin member list returns masked fields only
    try:
        r = http.get("/api/admin/members?page=2", token=admin.get("token"))
        d = json_or_none(r) or {}
        rows = d.get("results") or []
        bad = []
        for row in rows:
            if any(k in row for k in ("email", "phone", "id_number")):
                bad.append(row.get("id"))
            if "***@" not in str(row.get("email_masked", "")) or "****" not in str(row.get("phone_masked", "")):
                bad.append(row.get("id"))
        import re
        plain_emails = [e for e in re.findall(r"[A-Za-z0-9._%+-]+@example\.test", r.text) if "***@" not in e]
        ok = r.status == 200 and len(rows) == 20 and not bad and not plain_emails
        out.append(mk("D05", "admin member list returns masked email/phone/id_number only (no plaintext fields)", ok,
                      "status=%s rows=%s bad=%s" % (r.status, len(rows), bad[:5])))
    except Exception as e:
        out.append(mk("D05", "admin member list masking", False, repr(e)))
    return out
