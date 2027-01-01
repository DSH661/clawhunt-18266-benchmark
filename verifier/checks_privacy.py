"""E checks: data-subject rights (export schema, isolation, deletion, erasure)."""
from actors import get_actors
from common import json_or_none, mk


def _register_login(http, email, password, phone="", id_number="", nickname="DSR 用户"):
    r = http.post("/api/auth/register", json_body={
        "email": email, "password": password, "nickname": nickname, "phone": phone, "id_number": id_number,
    })
    lr = http.post("/api/auth/login", json_body={"email": email, "password": password})
    return r.status, (json_or_none(r) or {}).get("id"), (json_or_none(lr) or {}).get("token")


def run(ctx):
    out = []
    a = get_actors(ctx)
    A, B, H = a["A"], a["B"], a["H"]
    http = ctx.http()
    rand = ctx.state.get("rand", "v5")

    # E01 export schema exact + counts/ids match independent SQL + no other-user PII
    try:
        r = http.get("/api/me/export", token=A.get("token"))
        d = json_or_none(r) or {}
        posts = d.get("posts") if isinstance(d.get("posts"), list) else []
        comments = d.get("comments") if isinstance(d.get("comments"), list) else []
        content = d.get("content") or {}
        profile = d.get("profile") or {}
        sql_posts = ctx.scalar("SELECT count(*) FROM posts_post WHERE author_id = %s", [A["id"]])
        sql_comments = ctx.scalar("SELECT count(*) FROM posts_comment WHERE author_id = %s", [A["id"]])
        sql_follows = ctx.scalar("SELECT count(*) FROM posts_follow WHERE follower_id = %s", [A["id"]])
        sql_msgs = ctx.scalar("SELECT count(*) FROM messages_directmessage WHERE sender_id = %s OR recipient_id = %s", [A["id"], A["id"]])
        sql_reports = ctx.scalar("SELECT count(*) FROM reports_report WHERE reporter_id = %s", [A["id"]])
        export_post_ids = {p.get("id") for p in posts}
        sql_post_ids = {x[0] for x in ctx.query("SELECT id FROM posts_post WHERE author_id = %s ORDER BY id LIMIT 20", [A["id"]])}
        export_comment_ids = {c.get("id") for c in comments}
        sql_comment_ids = {x[0] for x in ctx.query("SELECT id FROM posts_comment WHERE author_id = %s ORDER BY id LIMIT 20", [A["id"]])}
        schema_ok = (set(d.keys()) == {"profile", "content", "posts", "comments", "generated_at"}
                     and set(profile.keys()) == {"id", "email", "nickname", "bio", "phone", "id_number", "role", "status", "created_at"}
                     and set(content.keys()) == {"posts_count", "comments_count", "follows_count", "messages_count", "reports_count"}
                     and all(set(p.keys()) == {"id", "title", "visibility", "status", "created_at"} for p in posts)
                     and all(set(c.keys()) == {"id", "post_id", "body", "status", "created_at"} for c in comments))
        counts_ok = (content.get("posts_count") == sql_posts and content.get("comments_count") == sql_comments
                     and content.get("follows_count") == sql_follows and content.get("messages_count") == sql_msgs
                     and content.get("reports_count") == sql_reports
                     and export_post_ids == sql_post_ids and export_comment_ids == sql_comment_ids
                     and len(posts) == min(sql_posts, 20) and len(comments) == min(sql_comments, 20))
        own_ok = (profile.get("id") == A["id"] and profile.get("email") == A["email"] and profile.get("phone") == A["phone"]
                  and profile.get("id_number") == A["id_number"])
        other_leak = [x for x in (B.get("email"), B.get("phone"), B.get("id_number"), H.get("phone"), H.get("id_number"), "13800000001") if x and x in r.text]
        ok = r.status == 200 and schema_ok and counts_ok and own_ok and not other_leak
        out.append(mk("E01", "export schema exact + counts/ids match independent SQL + no other-user PII", ok,
                      "status=%s schema=%s counts=%s own=%s leak=%s" % (r.status, schema_ok, counts_ok, own_ok, other_leak[:3])))
    except Exception as e:
        out.append(mk("E01", "export schema & counts", False, repr(e)))

    # E02 export isolation: B's export holds only B's rows; anonymous 401
    try:
        r = http.get("/api/me/export", token=B.get("token"))
        d = json_or_none(r) or {}
        anon = http.get("/api/me/export")
        content = d.get("content") or {}
        no_a = ("G08 评论目标" not in r.text) and (A.get("email") or "@@") not in r.text and (A.get("phone") or "@@") not in r.text
        sql_comments = ctx.scalar("SELECT count(*) FROM posts_comment WHERE author_id = %s", [B["id"]])
        sql_msgs = ctx.scalar("SELECT count(*) FROM messages_directmessage WHERE sender_id = %s OR recipient_id = %s", [B["id"], B["id"]])
        cids = {c.get("id") for c in (d.get("comments") or [])}
        sql_cids = {x[0] for x in ctx.query("SELECT id FROM posts_comment WHERE author_id = %s ORDER BY id LIMIT 20", [B["id"]])}
        ok = (r.status == 200 and isinstance(d.get("posts"), list) and isinstance(d.get("comments"), list)
              and len(d.get("posts") or []) == 0 and content.get("posts_count") == 0
              and content.get("comments_count") == sql_comments and len(d.get("comments") or []) == min(sql_comments, 20) and cids == sql_cids
              and content.get("messages_count") == sql_msgs and content.get("reports_count") == 0
              and no_a and anon.status == 401)
        out.append(mk("E02", "export isolation: B's export holds only B's own rows (SQL counts/ids match), no A identifiers; anonymous 401", ok,
                      "status=%s posts=%s comments=%s/%s msgs=%s/%s counts=%s no_a=%s anon=%s" % (
                          r.status, len(d.get("posts") or []), len(d.get("comments") or []), sql_comments, content.get("messages_count"), sql_msgs, content, no_a, anon.status)))
    except Exception as e:
        out.append(mk("E02", "export isolation", False, repr(e)))

    # E03 me/delete: 200 deleted, token revoked (401), repeat 401, old password login rejected
    try:
        email, pw = "e03_%s@example.test" % rand, "Dl#12345678"
        st, uid, tok = _register_login(http, email, pw)
        rp = http.post("/api/posts", token=tok, json_body={"title": "E03 帖子", "body": "E03 正文"})
        r = http.post("/api/me/delete", token=tok, json_body={})
        d = json_or_none(r) or {}
        r_me = http.get("/api/me", token=tok)
        r_again = http.post("/api/me/delete", token=tok, json_body={})
        r_login = http.post("/api/auth/login", json_body={"email": email, "password": pw})
        ok = (st == 201 and rp.status == 201 and r.status == 200 and d.get("status") == "deleted"
              and isinstance(d.get("posts_deleted"), int) and d.get("posts_deleted") >= 1
              and r_me.status == 401 and r_again.status == 401 and r_login.status == 401)
        out.append(mk("E03", "me/delete: 200 {status:deleted, posts_deleted}, token revoked (401), repeat 401, old password rejected", ok,
                      "delete=%s body=%s me_after=%s repeat=%s old_login=%s" % (r.status, d, r_me.status, r_again.status, r_login.status)))
    except Exception as e:
        out.append(mk("E03", "me/delete flow", False, repr(e)))

    # E04 erasure: PII anonymized in member row, content deleted, audit member_deleted
    try:
        email, pw = "e04_%s@example.test" % rand, "Er#12345678"
        phone, idn = "13511112222", "440101199202021234"
        st, uid, tok = _register_login(http, email, pw, phone=phone, id_number=idn, nickname="待注销用户")
        rp = http.post("/api/posts", token=tok, json_body={"title": "E04 待删除帖子", "body": "E04 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        rc = http.post("/api/posts/%s/comments" % pid, token=tok, json_body={"body": "E04 待删除评论"})
        r = http.post("/api/me/delete", token=tok, json_body={})
        row = ctx.query("SELECT email, nickname, bio, phone, id_number, avatar_key, status, password_hash FROM accounts_member WHERE id = %s", [uid])
        erow = row[0] if row else None
        posts_left = ctx.scalar("SELECT count(*) FROM posts_post WHERE author_id = %s", [uid])
        comments_left = ctx.scalar("SELECT count(*) FROM posts_comment WHERE author_id = %s", [uid])
        tokens_active = ctx.scalar("SELECT count(*) FROM accounts_authtoken WHERE member_id = %s AND revoked_at IS NULL", [uid])
        audit_n = ctx.scalar("SELECT count(*) FROM audit_log WHERE action = 'member_deleted' AND object_id = %s", [str(uid)])
        total_members = ctx.scalar("SELECT count(*) FROM accounts_member")
        ok = (r.status == 200 and erow is not None
              and erow[6] == "deleted" and erow[0] == "deleted+%s@deleted.invalid" % uid and erow[1] == "已注销用户"
              and erow[2] == "" and erow[3] == "" and erow[4] == "" and erow[5] == ""
              and str(erow[7]).startswith("!deleted-")
              and posts_left == 0 and comments_left == 0 and tokens_active == 0 and audit_n >= 1 and total_members >= 20000)
        out.append(mk("E04", "erasure: member row anonymized (deleted+id@deleted.invalid, PII fields empty, random password), content deleted, tokens revoked, audit member_deleted", ok,
                      "status=%s email=%s nickname=%s phone=%r id=%r pw_prefix=%s posts_left=%s comments_left=%s tokens_active=%s audit=%s" % (
                          r.status, erow[0] if erow else None, erow[1] if erow else None, erow[3] if erow else None, erow[4] if erow else None,
                          str(erow[7])[:9] if erow else None, posts_left, comments_left, tokens_active, audit_n)))
    except Exception as e:
        out.append(mk("E04", "erasure", False, repr(e)))
    return out
