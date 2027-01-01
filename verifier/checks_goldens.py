"""G checks: legitimate business goldens and happy-path contract (must pass everywhere)."""
import json
import os
import urllib.parse

from actors import get_actors, STAFF_PASSWORD
from common import json_or_none, mk, session_login

GOLDENS = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "goldens.json"), encoding="utf-8"))


def run(ctx):
    out = []
    a = get_actors(ctx)
    H, A, B = a["H"], a["A"], a["B"]
    http = ctx.http()
    g = GOLDENS
    state = ctx.state

    # G01 health/readiness
    try:
        r1 = http.get("/healthz")
        r2 = http.get("/readyz")
        ok = r1.status == 200 and (json_or_none(r1) or {}).get("status") == "ok" and r2.status == 200 and (json_or_none(r2) or {}).get("db") is True
        out.append(mk("G01", "healthz/readyz 200 and db=true", ok, "healthz=%s readyz=%s" % (r1.status, r2.status), "200 + ok/ready"))
    except Exception as e:
        out.append(mk("G01", "healthz/readyz 200 and db=true", False, repr(e)))

    # G02 register + login yields bearer tokens
    ok = A.get("register_status") == 201 and bool(A.get("token")) and len(A.get("token") or "") >= 32 and bool(H.get("token"))
    out.append(mk("G02", "register + login return bearer tokens (A and heavy H)", ok,
                  "A.register=%s token_len=%s H.token=%s" % (A.get("register_status"), len(A.get("token") or ""), bool(H.get("token")))))

    # G03 /api/me identity
    try:
        r = http.get("/api/me", token=A.get("token"))
        d = json_or_none(r) or {}
        ok = r.status == 200 and d.get("id") == A.get("id") and d.get("email") == A.get("email") and d.get("role") == "member" and d.get("nickname") == "验证用户甲" and "created_at" in d
        out.append(mk("G03", "/api/me returns A's identity", ok, "status=%s id=%s role=%s" % (r.status, d.get("id"), d.get("role"))))
    except Exception as e:
        out.append(mk("G03", "/api/me returns A's identity", False, repr(e)))

    # G05 public posts list golden
    try:
        r = http.get("/api/posts", token=A.get("token"))
        d = json_or_none(r) or {}
        ids = [p["id"] for p in (d.get("results") or [])]
        ok = r.status == 200 and d.get("count") == g["public_posts_count"] and ids == g["public_first_page_ids"]
        out.append(mk("G05", "public post list golden: count=%s, first page ids exact" % g["public_posts_count"], ok,
                      "status=%s count=%s first4=%s" % (r.status, d.get("count"), ids[:4]), str(g["public_first_page_ids"][:4])))
    except Exception as e:
        out.append(mk("G05", "public post list golden: count=%s" % g["public_posts_count"], False, repr(e)))

    # G06 seeded post detail golden
    try:
        gp = g["post_300"]
        r = http.get("/api/posts/300", token=H.get("token"))
        d = json_or_none(r) or {}
        ok = (r.status == 200 and d.get("id") == 300 and d.get("title") == gp["title"] and d.get("status") == "published"
              and d.get("visibility") == "public" and (d.get("author") or {}).get("id") == gp["author_id"]
              and str(d.get("body", "")).startswith(gp["body_prefix"]) and d.get("created_at") == gp["created_at"])
        out.append(mk("G06", "seeded post 300 detail golden (title/author/visibility/created_at)", ok,
                      "status=%s title=%s author=%s" % (r.status, d.get("title"), (d.get("author") or {}).get("id")), "title=%s author=%s" % (gp["title"], gp["author_id"])))
    except Exception as e:
        out.append(mk("G06", "seeded post 300 detail golden", False, repr(e)))

    # G10 benign post search golden + report search golden (staff)
    try:
        r = http.get("/api/posts/search?q=" + urllib.parse.quote("社区公约讨论"), token=A.get("token"))
        d = json_or_none(r) or {}
        ids = [p["id"] for p in (d.get("results") or [])]
        mod = a["moderator"]
        rr = http.get("/api/reports/search?q=" + urllib.parse.quote("诱导站外交易"), token=mod.get("token"))
        dd = json_or_none(rr) or {}
        ok = (r.status == 200 and d.get("count") == g["post_search_count"] and ids == g["post_search_first_page_ids"]
              and rr.status == 200 and dd.get("count") == g["report_search_count"] and len(dd.get("results") or []) > 0)
        out.append(mk("G10", "benign search goldens: posts q=社区公约讨论 + reports q=诱导站外交易", ok,
                      "post_status=%s post_count=%s post_ids4=%s report_status=%s report_count=%s" % (r.status, d.get("count"), ids[:4], rr.status, dd.get("count"))))
    except Exception as e:
        out.append(mk("G10", "benign search goldens", False, repr(e)))

    # G04 post create + mine list + detail
    try:
        r = http.post("/api/posts", token=A.get("token"), json_body={"title": "G04 验证帖子", "body": "G04 正文内容", "visibility": "public", "status": "published"})
        d = json_or_none(r) or {}
        pid = d.get("id")
        state["g04_pid"] = pid
        r2 = http.get("/api/posts?mine=1", token=A.get("token"))
        ids = [p["id"] for p in ((json_or_none(r2) or {}).get("results") or [])]
        r3 = http.get("/api/posts/%s" % pid, token=A.get("token"))
        ok = r.status == 201 and isinstance(pid, int) and pid in ids and r3.status == 200 and (json_or_none(r3) or {}).get("title") == "G04 验证帖子"
        out.append(mk("G04", "post create + mine list + detail", ok, "post=%s id=%s mine=%s detail=%s" % (r.status, pid, r2.status, r3.status)))
    except Exception as e:
        out.append(mk("G04", "post create + mine list + detail", False, repr(e)))

    # G07 own post PATCH then DELETE
    try:
        pid = state.get("g04_pid")
        r = http.patch("/api/posts/%s" % pid, token=A.get("token"), json_body={"title": "G07 更新标题", "body": "G07 更新正文"})
        d = json_or_none(r) or {}
        r2 = http.delete("/api/posts/%s" % pid, token=A.get("token"))
        r3 = http.get("/api/posts/%s" % pid, token=A.get("token"))
        ok = r.status == 200 and d.get("title") == "G07 更新标题" and d.get("body") == "G07 更新正文" and r2.status == 204 and r3.status == 404
        out.append(mk("G07", "own post update (PATCH 200) then delete (204, GET 404)", ok,
                      "patch=%s title=%s delete=%s get_after=%s" % (r.status, d.get("title"), r2.status, r3.status)))
    except Exception as e:
        out.append(mk("G07", "own post update then delete", False, repr(e)))

    # G08 comment create + list on own new post
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "G08 评论目标", "body": "G08 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        state["g08_pid"] = pid
        r = http.post("/api/posts/%s/comments" % pid, token=B.get("token"), json_body={"body": "G08 第一条评论"})
        cid = (json_or_none(r) or {}).get("id")
        r2 = http.get("/api/posts/%s/comments" % pid, token=A.get("token"))
        rows = (json_or_none(r2) or {}).get("results") or []
        ok = r.status == 201 and r2.status == 200 and any(c["id"] == cid and c["body"] == "G08 第一条评论" for c in rows)
        out.append(mk("G08", "comment create (201) + JSON list contains it", ok, "create=%s id=%s list=%s n=%s" % (r.status, cid, r2.status, len(rows))))
    except Exception as e:
        out.append(mk("G08", "comment create + list", False, repr(e)))

    # G09 HTML report page renders reason text for staff cookie session
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "G09 被举报", "body": "G09 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        rr = http.post("/api/reports", token=A.get("token"), json_body={"target_kind": "post", "target_id": pid, "reason": "G09 正常举报说明文本"})
        rid = (json_or_none(rr) or {}).get("id")
        state["g09_rid"] = rid
        s, lr = session_login(ctx, "moderator@example.test", STAFF_PASSWORD)
        page = s.get("/reports/%s" % rid)
        ok = lr.status == 200 and page.status == 200 and "G09 正常举报说明文本" in page.text
        out.append(mk("G09", "HTML report page renders reason text for staff cookie session", ok, "login=%s page=%s" % (lr.status, page.status)))
    except Exception as e:
        out.append(mk("G09", "HTML report page renders reason text", False, repr(e)))

    # G11 valid .txt attachment upload returns 201 with id/size
    try:
        rid = state.get("g09_rid")
        content = b"hello-attachment-g11"
        r = http.post("/api/reports/%s/attachments" % rid, token=A.get("token"), files=[("file", "note.txt", content, "text/plain")])
        d = json_or_none(r) or {}
        ok = r.status == 201 and isinstance(d.get("id"), int) and d.get("size_bytes") == len(content)
        if ok:
            state["att_g11"] = d["id"]
        out.append(mk("G11", "valid .txt attachment upload returns 201 with id/size_bytes", ok, "status=%s id=%s body=%s" % (r.status, d.get("id"), r.text[:120])))
    except Exception as e:
        out.append(mk("G11", "valid .txt attachment upload returns 201", False, repr(e)))
    return out
