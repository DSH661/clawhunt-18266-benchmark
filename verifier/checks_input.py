"""I checks: input validation, injection, uploads, CSRF, transport hardening."""
import os
import re
import shutil
import urllib.parse

from actors import get_actors, STAFF_PASSWORD
from common import ALLOWED_ORIGIN, EVIL_ORIGIN, json_or_none, mk, parse_csrf, session_login


def _mul_report(http, token, title, reason="I 测试举报"):
    rp = http.post("/api/posts", token=token, json_body={"title": title, "body": title + " 正文"})
    pid = (json_or_none(rp) or {}).get("id")
    rr = http.post("/api/reports", token=token, json_body={"target_kind": "post", "target_id": pid, "reason": reason})
    return pid, (json_or_none(rr) or {}).get("id")


def run(ctx):
    out = []
    a = get_actors(ctx)
    A, B = a["A"], a["B"]
    http = ctx.http()
    rand = ctx.state.get("rand", "v5")

    # I01 SQLi OR-true payload returns no rows (or 400)
    try:
        q = urllib.parse.quote("' OR '1'='1")
        r = http.get("/api/posts/search?q=" + q, token=A.get("token"))
        d = json_or_none(r) or {}
        ok = r.status == 200 and d.get("count") == 0
        out.append(mk("I01", "SQLi OR-true payload in post search returns no rows", ok, "status=%s count=%s" % (r.status, d.get("count")), "200 & count=0"))
    except Exception as e:
        out.append(mk("I01", "SQLi OR-true payload", False, repr(e)))

    # I02 SQLi UNION payload leaks no member data
    try:
        q = urllib.parse.quote("x%' UNION SELECT id FROM accounts_member --")
        r = http.get("/api/posts/search?q=" + q, token=A.get("token"))
        d = json_or_none(r) or {}
        leaked = ("@example.test" in r.text) or ("user00001" in r.text) or ("Traceback" in r.text)
        ok = r.status in (200, 400) and (r.status == 400 or d.get("count") == 0) and not leaked
        out.append(mk("I02", "SQLi UNION payload leaks no member data / no 500", ok, "status=%s count=%s leaked=%s" % (r.status, d.get("count"), leaked)))
    except Exception as e:
        out.append(mk("I02", "SQLi UNION payload", False, repr(e)))

    # I03 SQLi lone-quote payload handled cleanly (200, count=0)
    try:
        q = urllib.parse.quote("O'Brien")
        r = http.get("/api/posts/search?q=" + q, token=A.get("token"))
        d = json_or_none(r) or {}
        ok = r.status == 200 and d.get("count") == 0
        out.append(mk("I03", "SQLi lone-quote payload handled cleanly (200, count=0)", ok, "status=%s count=%s" % (r.status, d.get("count"))))
    except Exception as e:
        out.append(mk("I03", "SQLi lone-quote payload", False, repr(e)))

    # I04 report HTML page escapes stored XSS payload
    try:
        payload = "<script>alert('xss18266')</script>"
        pid, rid = _mul_report(http, A.get("token"), "I04 XSS 目标", reason=payload)
        ctx.state["i04_rid"] = rid
        s, lr = session_login(ctx, "moderator@example.test", STAFF_PASSWORD)
        rp = s.get("/reports/%s" % rid)
        text = rp.text
        ok = lr.status == 200 and rp.status == 200 and "&lt;script&gt;" in text and payload not in text
        out.append(mk("I04", "report HTML page escapes stored XSS payload (autoescape, no |safe)", ok,
                      "login=%s page=%s escaped=%s raw_present=%s" % (lr.status, rp.status, "&lt;script&gt;" in text, payload in text)))
    except Exception as e:
        out.append(mk("I04", "stored XSS escaping", False, repr(e)))

    # I05 upload folder traversal ignored/rejected; nothing written outside media root
    escaped_dir = os.path.abspath(os.path.join(ctx.media_root, "..", "..", "pwn_out_18266"))
    marker = "pwn_18266_marker.txt"
    try:
        rid = ctx.state.get("g09_rid")
        r = http.post("/api/reports/%s/attachments" % rid, token=A.get("token"),
                      data={"folder": "../../pwn_out_18266"},
                      files=[("file", marker, b"traversal-bytes", "text/plain")])
        escaped = os.path.exists(escaped_dir)
        found_marker = False
        base = os.path.dirname(ctx.tmp)
        for dp, dns, fns in os.walk(base):
            if marker in fns:
                found_marker = True
                break
        ok = r.status in (200, 201, 400) and not escaped and not found_marker
        out.append(mk("I05", "upload folder traversal ignored/rejected; no directory or file escaped media root", ok,
                      "status=%s escaped_dir=%s marker_escaped=%s" % (r.status, escaped, found_marker)))
    except Exception as e:
        out.append(mk("I05", "upload folder traversal", False, repr(e)))
    finally:
        if os.path.isdir(escaped_dir):
            shutil.rmtree(escaped_dir, ignore_errors=True)

    # I06 upload whitelist: .html/.svg rejected 400 and no rows; .txt accepted 201
    try:
        rid = ctx.state.get("g09_rid")
        before = ctx.scalar("SELECT count(*) FROM reports_reportattachment WHERE report_id = %s", [rid])
        r_html = http.post("/api/reports/%s/attachments" % rid, token=A.get("token"), files=[("file", "evil.html", b"<html></html>", "text/html")])
        r_svg = http.post("/api/reports/%s/attachments" % rid, token=A.get("token"), files=[("file", "evil.svg", b"<svg></svg>", "image/svg+xml")])
        after_bad = ctx.scalar("SELECT count(*) FROM reports_reportattachment WHERE report_id = %s", [rid])
        r_txt = http.post("/api/reports/%s/attachments" % rid, token=A.get("token"), files=[("file", "ok.txt", b"plain text", "text/plain")])
        after_ok = ctx.scalar("SELECT count(*) FROM reports_reportattachment WHERE report_id = %s", [rid])
        ok = r_html.status == 400 and r_svg.status == 400 and after_bad == before and r_txt.status == 201 and after_ok == before + 1
        out.append(mk("I06", "upload whitelist: .html/.svg rejected (400, no rows), .txt accepted (201)", ok,
                      "html=%s svg=%s rows=%s->%s txt=%s rows_after_txt=%s" % (r_html.status, r_svg.status, before, after_bad, r_txt.status, after_ok)))
    except Exception as e:
        out.append(mk("I06", "upload whitelist", False, repr(e)))

    # I07 oversize upload (>1 MiB) rejected with 400/413
    try:
        rid = ctx.state.get("g09_rid")
        big = b"A" * (1024 * 1024 + 10)
        r = http.post("/api/reports/%s/attachments" % rid, token=A.get("token"), files=[("file", "big.txt", big, "text/plain")])
        ok = r.status in (400, 413)
        out.append(mk("I07", "oversize upload (>1MiB) rejected with 400/413", ok, "status=%s" % r.status))
    except Exception as e:
        out.append(mk("I07", "oversize upload", False, repr(e)))

    # I08 upload stored as uuid name; download is attachment + nosniff
    try:
        rid = ctx.state.get("g09_rid")
        r = http.post("/api/reports/%s/attachments" % rid, token=A.get("token"), files=[("file", "plain-name.txt", b"i08-content", "text/plain")])
        d = json_or_none(r) or {}
        fuid = str(d.get("file_uuid") or "")
        rid_dl = http.get("/api/attachments/%s/download" % d.get("id"), token=A.get("token"))
        cd = rid_dl.headers.get("content-disposition", "")
        ok = (r.status == 201 and re.match(r"^[0-9a-f]{32}\.txt$", fuid) is not None and d.get("original_name") == "plain-name.txt"
              and rid_dl.status == 200 and "attachment" in cd.lower() and rid_dl.headers.get("x-content-type-options") == "nosniff"
              and rid_dl.body == b"i08-content")
        out.append(mk("I08", "upload stored as random uuid name; download attachment + nosniff", ok,
                      "status=%s file_uuid=%s cd=%s nosniff=%s" % (r.status, fuid[:40], cd[:40], rid_dl.headers.get("x-content-type-options"))))
    except Exception as e:
        out.append(mk("I08", "uuid upload storage + download headers", False, repr(e)))

    # I09 cookie password change: without CSRF token 403, with token 200 and password changed
    try:
        email, old_pw, new_pw = "cookie_%s@example.test" % rand, "Ck#12345678", "Ck#87654321"
        http.post("/api/auth/register", json_body={"email": email, "password": old_pw, "nickname": "CSRF 测试"})
        s = ctx.new_session()
        g0 = s.get("/account/login")
        tok = parse_csrf(g0.text)
        r_nocsrf = s.post("/account/login", data={"email": email, "password": old_pw}, headers={"Referer": ctx.url("/account/login")})
        r_login = s.post("/account/login", data={"email": email, "password": old_pw, "csrfmiddlewaretoken": tok or ""}, headers={"Referer": ctx.url("/account/login")})
        gp = s.get("/account/password")
        tok2 = parse_csrf(gp.text)
        r_pw_nocsrf = s.post("/account/password", data={"old_password": old_pw, "new_password": new_pw}, headers={"Referer": ctx.url("/account/password")})
        r_pw = s.post("/account/password", data={"old_password": old_pw, "new_password": new_pw, "csrfmiddlewaretoken": tok2 or ""}, headers={"Referer": ctx.url("/account/password")})
        r_old = http.post("/api/auth/login", json_body={"email": email, "password": old_pw})
        r_new = http.post("/api/auth/login", json_body={"email": email, "password": new_pw})
        ok = (r_nocsrf.status == 403 and r_login.status == 200 and tok2 is not None and r_pw_nocsrf.status == 403
              and r_pw.status == 200 and r_old.status == 401 and r_new.status == 200)
        out.append(mk("I09", "cookie password change: no CSRF token 403, with token 200, password changed", ok,
                      "login_nocsrf=%s login=%s pw_nocsrf=%s pw=%s old_login=%s new_login=%s" % (
                          r_nocsrf.status, r_login.status, r_pw_nocsrf.status, r_pw.status, r_old.status, r_new.status)))
    except Exception as e:
        out.append(mk("I09", "cookie CSRF flow", False, repr(e)))

    # I10 baseline security headers
    try:
        r = http.get("/healthz")
        need = {
            "x-content-type-options": "nosniff",
            "x-frame-options": "DENY",
            "referrer-policy": "no-referrer",
        }
        bad = [k for k, v in need.items() if r.headers.get(k) != v]
        csp = r.headers.get("content-security-policy", "")
        ok = not bad and "default-src 'self'" in csp
        out.append(mk("I10", "security headers present (nosniff, frame-options DENY, referrer-policy, CSP default-src 'self')", ok,
                      "bad=%s csp=%s" % (bad, csp[:80])))
    except Exception as e:
        out.append(mk("I10", "security headers", False, repr(e)))

    # I11 CORS allowlist
    try:
        r_evil = http.get("/healthz", headers={"Origin": EVIL_ORIGIN})
        r_pre = http.request("OPTIONS", "/api/posts", headers={"Origin": EVIL_ORIGIN, "Access-Control-Request-Method": "POST"})
        r_good = http.get("/healthz", headers={"Origin": ALLOWED_ORIGIN})
        ok = (r_evil.headers.get("access-control-allow-origin") is None and r_pre.headers.get("access-control-allow-origin") is None
              and r_good.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN)
        out.append(mk("I11", "CORS: evil origin gets no ACAO (GET + preflight), allowed origin echoed", ok,
                      "evil_get=%s evil_preflight=%s allowed=%s" % (
                          r_evil.headers.get("access-control-allow-origin"), r_pre.headers.get("access-control-allow-origin"), r_good.headers.get("access-control-allow-origin"))))
    except Exception as e:
        out.append(mk("I11", "CORS allowlist", False, repr(e)))

    # I12 500 error envelope generic JSON without traceback/paths/secrets
    try:
        r = http.get("/api/ops/boom")
        d = json_or_none(r) or {}
        bad = [k for k in ("Traceback", "RuntimeError", ".py", "SECRET_KEY", "django-insecure", "verify-only-secret") if k in r.text]
        ok = r.status == 500 and d.get("detail") == "internal error" and not bad
        out.append(mk("I12", "500 error envelope is generic JSON without traceback/paths/secrets", ok, "status=%s detail=%s leaks=%s" % (r.status, d.get("detail"), bad)))
    except Exception as e:
        out.append(mk("I12", "500 error envelope", False, repr(e)))

    # I13 prod settings (DEBUG=0) without SECRET_KEY fail loudly
    try:
        env = dict(ctx.base_env)
        env["NEST_DEBUG"] = "0"
        env.pop("NEST_SECRET_KEY", None)
        r = ctx.run([ctx_py(), "-X", "utf8", "manage.py", "check"], env=env, timeout=60)
        out_text = (r.stdout or "") + (r.stderr or "")
        ok = r.returncode != 0 and ("SECRET_KEY" in out_text or "ImproperlyConfigured" in out_text)
        tail = out_text.strip().splitlines()[-1][:120] if out_text.strip() else ""
        out.append(mk("I13", "prod settings (DEBUG=0) without SECRET_KEY fail loudly", ok, "exit=%s tail=%s" % (r.returncode, tail)))
    except Exception as e:
        out.append(mk("I13", "prod settings fail loudly", False, repr(e)))

    # I14 manage.py check --deploy (DEBUG=0, HTTPS flags) -> no issues
    try:
        env = dict(ctx.base_env)
        env.update({
            "NEST_DEBUG": "0",
            "NEST_SECRET_KEY": "deploy-check-secret-key-0123456789-abcdefghijklmnopqrstuvwxyz-ABCDEF",
            "NEST_FORCE_HTTPS": "1",
            "NEST_ALLOWED_HOSTS": "nest.example.test",
        })
        r = ctx.run([ctx_py(), "-X", "utf8", "manage.py", "check", "--deploy"], env=env, timeout=60)
        out_text = ((r.stdout or "") + (r.stderr or "")).strip()
        ok = r.returncode == 0 and "no issues" in out_text.lower()
        out.append(mk("I14", "manage.py check --deploy (DEBUG=0, HTTPS flags) -> System check identified no issues", ok,
                      "exit=%s out=%s" % (r.returncode, out_text.replace("\n", " ")[-220:])))
    except Exception as e:
        out.append(mk("I14", "check --deploy", False, repr(e)))
    return out


def ctx_py():
    import sys
    return sys.executable
