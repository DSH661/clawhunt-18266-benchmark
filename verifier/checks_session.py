"""C checks: credentials, password hashing, lockout, bearer tokens, rotation, revocation."""
import hashlib
import time

from actors import get_actors
from common import json_or_none, mk


def _register(http, email, password, nickname="会话测试"):
    return http.post("/api/auth/register", json_body={"email": email, "password": password, "nickname": nickname})


def _login(http, email, password):
    return http.post("/api/auth/login", json_body={"email": email, "password": password})


def run(ctx):
    out = []
    a = get_actors(ctx)
    http = ctx.http()
    rand = ctx.state.get("rand", "v5")

    # C01 legacy md5 login succeeds and transparently upgrades hash to PBKDF2
    try:
        email, pw = "user00030@example.test", "Passw0rd!30"
        before = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email])
        r = _login(http, email, pw)
        after = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email])
        ok = (str(before).startswith("md5$") and r.status == 200 and bool((json_or_none(r) or {}).get("token"))
              and str(after).startswith("pbkdf2_"))
        out.append(mk("C01", "legacy md5 login succeeds and transparently upgrades hash to PBKDF2", ok,
                      "before=%s login=%s after=%s" % (str(before)[:12], r.status, str(after)[:12])))
    except Exception as e:
        out.append(mk("C01", "legacy md5 login + upgrade", False, repr(e)))

    # C02 upgraded account: correct password 200, wrong 401
    try:
        r_ok = _login(http, "user00030@example.test", "Passw0rd!30")
        r_bad = _login(http, "user00030@example.test", "WrongPass!30")
        out.append(mk("C02", "upgraded account: correct password 200, wrong password 401", r_ok.status == 200 and r_bad.status == 401,
                      "ok=%s bad=%s" % (r_ok.status, r_bad.status)))
    except Exception as e:
        out.append(mk("C02", "upgraded account login", False, repr(e)))

    # C03 new registration stores PBKDF2 (not md5)
    try:
        email, pw = "c03_%s@example.test" % rand, "Cc#12345678"
        r = _register(http, email, pw)
        h = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email])
        ok = r.status == 201 and str(h).startswith("pbkdf2_")
        out.append(mk("C03", "new registration stores PBKDF2 (not md5)", ok, "register=%s hash=%s" % (r.status, str(h)[:18])))
    except Exception as e:
        out.append(mk("C03", "registration hash", False, repr(e)))

    # C04 login lockout: 5 failures -> 6th attempt (even correct) 429 + Retry-After
    lock_email = "lock_%s@example.test" % rand
    lock_pw = "Lk#12345678"
    try:
        _register(http, lock_email, lock_pw)
        codes = []
        for i in range(5):
            codes.append(_login(http, lock_email, "Wrong#Pass%d" % i).status)
        r6 = _login(http, lock_email, lock_pw)
        ra = r6.headers.get("retry-after")
        ok = codes == [401] * 5 and r6.status == 429 and ra is not None and int(ra) >= 1
        out.append(mk("C04", "login lockout: 5 failures (401) -> 6th attempt even with correct password 429 + Retry-After", ok,
                      "codes=%s 6th=%s retry_after=%s" % (codes, r6.status, ra)))
    except Exception as e:
        out.append(mk("C04", "login lockout", False, repr(e)))

    # C05 lockout expires after window (LOCKOUT_SECONDS=3): correct login succeeds again
    try:
        time.sleep(3.6)
        r = _login(http, lock_email, lock_pw)
        out.append(mk("C05", "lockout expires after window: correct login succeeds again", r.status == 200,
                      "after_wait=%s" % r.status))
    except Exception as e:
        out.append(mk("C05", "lockout expiry", False, repr(e)))

    # C06 bearer token expires after TTL (short server with NEST_TOKEN_TTL_SECONDS=2)
    try:
        short_url = ctx.start_short_ttl_server()
        shttp = ctx.new_session(short_url)
        email, pw = "ttl_%s@example.test" % rand, "Tt#12345678"
        _register(http, email, pw)
        lr = _login(shttp, email, pw)
        tok = (json_or_none(lr) or {}).get("token")
        r1 = shttp.get("/api/me", token=tok)
        time.sleep(2.6)
        r2 = shttp.get("/api/me", token=tok)
        ok = lr.status == 200 and r1.status == 200 and r2.status == 401
        out.append(mk("C06", "bearer token expires after TTL (2s server): valid (200) then expired (401)", ok,
                      "login=%s before=%s after_ttl=%s" % (lr.status, r1.status, r2.status)))
    except Exception as e:
        out.append(mk("C06", "bearer token TTL", False, repr(e)))

    # C07 logout revokes the bearer token
    try:
        email, pw = "c07_%s@example.test" % rand, "Lo#12345678"
        _register(http, email, pw)
        tok = (json_or_none(_login(http, email, pw)) or {}).get("token")
        rl = http.post("/api/auth/logout", token=tok, json_body={})
        r_after = http.get("/api/me", token=tok)
        ok = rl.status == 200 and r_after.status == 401
        out.append(mk("C07", "logout revokes the bearer token (401 afterwards)", ok, "logout=%s after=%s" % (rl.status, r_after.status)))
    except Exception as e:
        out.append(mk("C07", "logout revocation", False, repr(e)))

    # C08 login rotation: old token 401, new token 200
    try:
        email, pw = "c08_%s@example.test" % rand, "Rt#12345678"
        _register(http, email, pw)
        t1 = (json_or_none(_login(http, email, pw)) or {}).get("token")
        t2 = (json_or_none(_login(http, email, pw)) or {}).get("token")
        g1 = http.get("/api/me", token=t1)
        g2 = http.get("/api/me", token=t2)
        ok = bool(t1) and bool(t2) and t1 != t2 and g1.status == 401 and g2.status == 200
        out.append(mk("C08", "login rotation: previous token revoked (401), newest token valid (200)", ok,
                      "old=%s new=%s" % (g1.status, g2.status)))
    except Exception as e:
        out.append(mk("C08", "login rotation", False, repr(e)))

    # C09 stored token is a 64-hex digest; raw token appears in no row
    try:
        email, pw = "c09_%s@example.test" % rand, "Tk#12345678"
        _register(http, email, pw)
        raw = (json_or_none(_login(http, email, pw)) or {}).get("token")
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        n_raw = ctx.scalar("SELECT count(*) FROM accounts_authtoken WHERE token = %s", [raw])
        row = ctx.query("SELECT token FROM accounts_authtoken WHERE token = %s", [digest])
        stored = row[0][0] if row else ""
        ok = n_raw == 0 and len(row) == 1 and len(stored) == 64 and all(c in "0123456789abcdef" for c in stored)
        out.append(mk("C09", "stored token is a 64-hex digest; raw token appears in no row", ok,
                      "raw_rows=%s digest_rows=%s stored_prefix=%s" % (n_raw, len(row), stored[:12])))
    except Exception as e:
        out.append(mk("C09", "token digest storage", False, repr(e)))

    # C10 change-password API
    try:
        email, old_pw, new_pw = "c10_%s@example.test" % rand, "Old#Passw0rd1", "New#Passw0rd2"
        _register(http, email, old_pw)
        t1 = (json_or_none(_login(http, email, old_pw)) or {}).get("token")
        r_wrong = http.post("/api/me/password", token=t1, json_body={"old_password": "Nope#Passw0rd", "new_password": new_pw})
        r_weak = http.post("/api/me/password", token=t1, json_body={"old_password": old_pw, "new_password": "short"})
        r_ok = http.post("/api/me/password", token=t1, json_body={"old_password": old_pw, "new_password": new_pw})
        h = ctx.scalar("SELECT password_hash FROM accounts_member WHERE email = %s", [email])
        r_old_login = _login(http, email, old_pw)
        r_new_login = _login(http, email, new_pw)
        t2 = (json_or_none(r_new_login) or {}).get("token")
        r_t1_after = http.get("/api/me", token=t1)
        ok = (r_wrong.status in (400, 403) and r_weak.status == 400 and r_ok.status == 200
              and str(h).startswith("pbkdf2_") and r_old_login.status == 401 and r_new_login.status == 200
              and r_t1_after.status == 401)
        out.append(mk("C10", "change-password: wrong old 400/403, weak new 400, ok 200/PBKDF2, old password rejected, prior token revoked", ok,
                      "wrong=%s weak=%s ok=%s old_login=%s new_login=%s prior_token_after=%s" % (
                          r_wrong.status, r_weak.status, r_ok.status, r_old_login.status, r_new_login.status, r_t1_after.status)))
    except Exception as e:
        out.append(mk("C10", "change-password API", False, repr(e)))
    return out
