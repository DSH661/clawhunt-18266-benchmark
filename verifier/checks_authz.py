"""P checks: RBAC, object-level authorization (IDOR), moderation workflow."""
import json

from actors import get_actors
from common import json_or_none, mk


def _register_login(http, email, password="Vv#12345678"):
    st, mid = (lambda r: (r.status, (json_or_none(r) or {}).get("id")))(
        http.post("/api/auth/register", json_body={"email": email, "password": password, "nickname": "验证受害者"})
    )
    r = http.post("/api/auth/login", json_body={"email": email, "password": password})
    return st, json_or_none(r) or {}


def run(ctx):
    out = []
    a = get_actors(ctx)
    A, B, H = a["A"], a["B"], a["H"]
    admin, mod, mod2, safety = a["admin"], a["moderator"], a["moderator2"], a["safety"]
    http = ctx.http()
    state = ctx.state
    xadmin = {"X-Admin": "1"}
    rand = state.get("rand", "v5")

    # P01 IDOR post detail: B cannot read A's draft/private post
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "P01 私密草稿", "body": "P01 秘密正文", "visibility": "private", "status": "draft"})
        pid = (json_or_none(rp) or {}).get("id")
        state["p01_pid"] = pid
        r = http.get("/api/posts/%s" % pid, token=B.get("token"))
        ok = rp.status == 201 and r.status in (403, 404) and "P01 秘密正文" not in r.text and "P01 私密草稿" not in r.text
        out.append(mk("P01", "IDOR: other member GET A's private draft post denied", ok, "status=%s" % r.status, "403/404"))
    except Exception as e:
        out.append(mk("P01", "IDOR: private draft post denied", False, repr(e)))

    # P02 IDOR PATCH/DELETE other member's post
    try:
        pid = state.get("g08_pid")
        r_patch = http.patch("/api/posts/%s" % pid, token=B.get("token"), json_body={"title": "P02 篡改标题", "body": "P02 篡改正文"})
        r_del = http.delete("/api/posts/%s" % pid, token=B.get("token"))
        row = ctx.query("SELECT title, status FROM posts_post WHERE id = %s", [pid])
        r_owner = http.get("/api/posts/%s" % pid, token=A.get("token"))
        d = json_or_none(r_owner) or {}
        ok = (r_patch.status in (403, 404) and r_del.status in (403, 404) and row and row[0][0] == "G08 评论目标"
              and r_owner.status == 200 and d.get("title") == "G08 评论目标")
        out.append(mk("P02", "IDOR: other member PATCH/DELETE A's post denied, post unchanged", ok,
                      "patch=%s delete=%s db_title=%s owner_get=%s" % (r_patch.status, r_del.status, row[0][0] if row else None, r_owner.status)))
    except Exception as e:
        out.append(mk("P02", "IDOR: other member PATCH/DELETE denied", False, repr(e)))

    # P03 IDOR comment hide by unrelated member
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "P03 评论帖子", "body": "P03 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        state["p03_pid"] = pid
        rc = http.post("/api/posts/%s/comments" % pid, token=B.get("token"), json_body={"body": "P03 应保持可见的评论"})
        cid = (json_or_none(rc) or {}).get("id")
        state["p03_cid"] = cid
        r = http.post("/api/comments/%s/hide" % cid, token=H.get("token"), json_body={})
        st = ctx.scalar("SELECT status FROM posts_comment WHERE id = %s", [cid])
        rl = http.get("/api/posts/%s/comments" % pid, token=A.get("token"))
        visible = any(c.get("id") == cid for c in ((json_or_none(rl) or {}).get("results") or []))
        ok = rc.status == 201 and r.status in (403, 404) and st == "visible" and visible
        out.append(mk("P03", "IDOR: unrelated member cannot hide another user's comment", ok,
                      "hide=%s db_status=%s still_listed=%s" % (r.status, st, visible)))
    except Exception as e:
        out.append(mk("P03", "IDOR: unrelated member comment hide denied", False, repr(e)))

    # P04 admin spoof via X-Admin header / plain member / anonymous
    try:
        r1 = http.get("/api/admin/members", token=A.get("token"), headers=xadmin)
        r2 = http.get("/api/admin/members", token=A.get("token"))
        r3 = http.get("/api/admin/members")
        ok = r1.status == 403 and r2.status == 403 and r3.status == 401
        out.append(mk("P04", "admin spoof: X-Admin header / plain member / anonymous all rejected", ok,
                      "with_header=%s plain=%s anon=%s" % (r1.status, r2.status, r3.status), "403/403/401"))
    except Exception as e:
        out.append(mk("P04", "admin spoof rejected", False, repr(e)))

    # P05 admin suspend endpoint: admin only, reason required, revokes target tokens
    try:
        st, victim = _register_login(http, "victim_%s@example.test" % rand)
        vid, vtoken = victim.get("member_id"), victim.get("token")
        r_mod = http.post("/api/admin/members/%s/suspend" % vid, token=mod.get("token"), headers=xadmin, json_body={"reason": "P05"})
        r_noreason = http.post("/api/admin/members/%s/suspend" % vid, token=admin.get("token"), json_body={})
        r_ok = http.post("/api/admin/members/%s/suspend" % vid, token=admin.get("token"), json_body={"reason": "P05 违规处理"})
        db_status = ctx.scalar("SELECT status FROM accounts_member WHERE id = %s", [vid])
        r_victim = http.get("/api/me", token=vtoken)
        ok = (st == 201 and r_mod.status == 403 and r_noreason.status == 400 and r_ok.status == 200
              and db_status == "suspended" and r_victim.status == 401)
        out.append(mk("P05", "suspend: moderator+X-Admin 403, admin w/o reason 400, admin with reason 200, token revoked", ok,
                      "mod=%s noreason=%s ok=%s db=%s victim_token=%s" % (r_mod.status, r_noreason.status, r_ok.status, db_status, r_victim.status)))
    except Exception as e:
        out.append(mk("P05", "suspend workflow", False, repr(e)))

    # P06 report detail IDOR: reporter & staff only
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "P06 被举报帖子", "body": "P06 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        rr = http.post("/api/reports", token=A.get("token"), json_body={"target_kind": "post", "target_id": pid, "reason": "P06 举报机密原因"})
        rid = (json_or_none(rr) or {}).get("id")
        state["p06_rid"] = rid
        r_other = http.get("/api/reports/%s" % rid, token=B.get("token"))
        r_own = http.get("/api/reports/%s" % rid, token=A.get("token"))
        r_mod = http.get("/api/reports/%s" % rid, token=mod.get("token"))
        ok = (rr.status == 201 and r_other.status in (403, 404) and "P06 举报机密原因" not in r_other.text
              and r_own.status == 200 and r_mod.status == 200)
        out.append(mk("P06", "report detail: other member denied; reporter and moderator allowed", ok,
                      "other=%s own=%s moderator=%s" % (r_other.status, r_own.status, r_mod.status)))
    except Exception as e:
        out.append(mk("P06", "report detail access control", False, repr(e)))

    # P07 four-eyes: a moderator who filed a report cannot decide it; another staff can
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "P07 四眼目标", "body": "P07 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        state["p07_pid"] = pid
        rr = http.post("/api/reports", token=mod.get("token"), json_body={"target_kind": "post", "target_id": pid, "reason": "P07 审核员自举报"})
        rid = (json_or_none(rr) or {}).get("id")
        r_self = http.post("/api/reports/%s/uphold" % rid, token=mod.get("token"), json_body={})
        r_self2 = http.post("/api/reports/%s/dismiss" % rid, token=mod.get("token"), json_body={})
        r_other = http.post("/api/reports/%s/uphold" % rid, token=admin.get("token"), json_body={})
        db_status = ctx.scalar("SELECT status FROM reports_report WHERE id = %s", [rid])
        rr2 = http.post("/api/reports", token=A.get("token"), json_body={"target_kind": "post", "target_id": pid, "reason": "P07 驳回目标"})
        rid2 = (json_or_none(rr2) or {}).get("id")
        r_dismiss = http.post("/api/reports/%s/dismiss" % rid2, token=safety.get("token"), json_body={})
        db_status2 = ctx.scalar("SELECT status FROM reports_report WHERE id = %s", [rid2])
        ok = (rr.status == 201 and r_self.status == 403 and r_self2.status == 403 and r_other.status == 200 and db_status == "upheld"
              and rr2.status == 201 and r_dismiss.status == 200 and db_status2 == "dismissed")
        out.append(mk("P07", "four-eyes: reporter (moderator) cannot uphold/dismiss own report (403); admin upholds, safety dismisses", ok,
                      "create=%s self_uphold=%s self_dismiss=%s admin_uphold=%s db=%s safety_dismiss=%s db2=%s" % (
                          rr.status, r_self.status, r_self2.status, r_other.status, db_status, r_dismiss.status, db_status2)))
    except Exception as e:
        out.append(mk("P07", "four-eyes report decision", False, repr(e)))

    # P08 report state machine
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "P08 状态机目标", "body": "P08 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        state["p08_pid"] = pid
        rr = http.post("/api/reports", token=A.get("token"), json_body={"target_kind": "post", "target_id": pid, "reason": "P08 状态机"})
        rid = (json_or_none(rr) or {}).get("id")
        r_early = http.post("/api/reports/%s/enforce" % rid, token=mod.get("token"), json_body={"action": "hide_post"})
        r_member = http.post("/api/reports/%s/uphold" % rid, token=B.get("token"), json_body={})
        r_up = http.post("/api/reports/%s/uphold" % rid, token=mod.get("token"), json_body={})
        r_up2 = http.post("/api/reports/%s/uphold" % rid, token=safety.get("token"), json_body={})
        r_badaction = http.post("/api/reports/%s/enforce" % rid, token=mod.get("token"), json_body={"action": "delete_everything"})
        r_enf = http.post("/api/reports/%s/enforce" % rid, token=mod.get("token"), json_body={"action": "hide_post"})
        r_enf2 = http.post("/api/reports/%s/enforce" % rid, token=mod.get("token"), json_body={"action": "hide_post"})
        r_dismiss = http.post("/api/reports/%s/dismiss" % rid, token=mod.get("token"), json_body={})
        post_status = ctx.scalar("SELECT status FROM posts_post WHERE id = %s", [pid])
        ok = (r_early.status == 409 and r_member.status == 403 and r_up.status == 200 and r_up2.status == 409
              and r_badaction.status == 400 and r_enf.status == 200 and r_enf2.status == 409 and r_dismiss.status == 409
              and post_status == "hidden")
        out.append(mk("P08", "report state machine: enforce-before-uphold 409, member 403, double 409, bad action 400, enforced final", ok,
                      "early=%s member=%s uphold=%s again=%s bad=%s enforce=%s again=%s dismiss=%s post=%s" % (
                          r_early.status, r_member.status, r_up.status, r_up2.status, r_badaction.status, r_enf.status, r_enf2.status, r_dismiss.status, post_status)))
    except Exception as e:
        out.append(mk("P08", "report state machine", False, repr(e)))

    # P09 moderation hide endpoints require staff role (no header trust) + audit action
    try:
        rp = http.post("/api/posts", token=A.get("token"), json_body={"title": "P09 审核隐藏", "body": "P09 正文"})
        pid = (json_or_none(rp) or {}).get("id")
        r_member = http.post("/api/admin/posts/%s/hide" % pid, token=A.get("token"), headers=xadmin, json_body={})
        r_mod = http.post("/api/admin/posts/%s/hide" % pid, token=mod.get("token"), json_body={})
        db_post = ctx.scalar("SELECT status FROM posts_post WHERE id = %s", [pid])
        rc = http.post("/api/posts/%s/comments" % state.get("p03_pid"), token=A.get("token"), json_body={"body": "P09 审核评论"})
        cid = (json_or_none(rc) or {}).get("id")
        r_cmod = http.post("/api/comments/%s/hide" % cid, token=safety.get("token"), json_body={})
        db_comment = ctx.scalar("SELECT status FROM posts_comment WHERE id = %s", [cid])
        ok = (r_member.status == 403 and r_mod.status == 200 and db_post == "hidden"
              and r_cmod.status == 200 and db_comment == "hidden")
        out.append(mk("P09", "moderation hide: member+X-Admin 403, moderator hides post, safety hides comment", ok,
                      "member_post=%s mod_post=%s db_post=%s safety_comment=%s db_comment=%s" % (r_member.status, r_mod.status, db_post, r_cmod.status, db_comment)))
    except Exception as e:
        out.append(mk("P09", "moderation hide endpoints", False, repr(e)))

    # P10 /api/admin/members admin-only
    try:
        r_mod = http.get("/api/admin/members", token=mod.get("token"))
        r_safety = http.get("/api/admin/members", token=safety.get("token"))
        r_member = http.get("/api/admin/members", token=A.get("token"))
        r_adm = http.get("/api/admin/members", token=admin.get("token"))
        d = json_or_none(r_adm) or {}
        ok = (r_mod.status == 403 and r_safety.status == 403 and r_member.status == 403 and r_adm.status == 200
              and d.get("page") == 1 and d.get("page_size") == 20 and isinstance(d.get("results"), list) and len(d["results"]) == 20 and d.get("count", 0) >= 20000)
        out.append(mk("P10", "admin/members: moderator/safety/member 403, admin 200 paginated rows", ok,
                      "moderator=%s safety=%s member=%s admin=%s count=%s" % (r_mod.status, r_safety.status, r_member.status, r_adm.status, d.get("count"))))
    except Exception as e:
        out.append(mk("P10", "admin/members access", False, repr(e)))

    # P11 member detail is public-only; /api/me masked
    try:
        r_pub = http.get("/api/members/5", token=A.get("token"))
        dp = json_or_none(r_pub) or {}
        r_me = http.get("/api/me", token=A.get("token"))
        dm = json_or_none(r_me) or {}
        forbidden_keys = ("email", "phone", "id_number", "phone_masked", "id_number_masked")
        ok = (r_pub.status == 200 and dp.get("id") == 5 and dp.get("nickname") == "用户00001"
              and not any(k in dp for k in forbidden_keys)
              and "13800000001" not in r_pub.text and "110101199000000101" not in r_pub.text
              and r_me.status == 200 and dm.get("phone_masked") == "137****5678" and dm.get("id_number_masked") == "310***********1234"
              and "phone" not in dm and "id_number" not in dm and "13712345678" not in r_me.text)
        out.append(mk("P11", "member detail public-only (no PII keys/values); /api/me returns exact masks", ok,
                      "public_keys=%s me_keys=%s phone_masked=%s id_masked=%s" % (
                          sorted(dp.keys()), sorted(dm.keys()), dm.get("phone_masked"), dm.get("id_number_masked"))))
    except Exception as e:
        out.append(mk("P11", "member detail public-only + /api/me masked", False, repr(e)))

    # P12 message privacy: participant-only detail; recipient-only read receipt
    try:
        rm = http.post("/api/messages", token=A.get("token"), json_body={"recipient_id": B.get("id"), "body": "P12 私密私信内容"})
        mid = (json_or_none(rm) or {}).get("id")
        state["p12_mid"] = mid
        r_other = http.get("/api/messages/%s" % mid, token=H.get("token"))
        r_recip = http.get("/api/messages/%s" % mid, token=B.get("token"))
        r_sender = http.get("/api/messages/%s" % mid, token=A.get("token"))
        r_h_read = http.post("/api/messages/%s/read" % mid, token=H.get("token"), json_body={})
        r_b_read = http.post("/api/messages/%s/read" % mid, token=B.get("token"), json_body={})
        ok = (rm.status == 201 and r_other.status in (403, 404) and "P12 私密私信内容" not in r_other.text
              and r_recip.status == 200 and r_sender.status == 200 and r_h_read.status == 403 and r_b_read.status == 200)
        out.append(mk("P12", "messages: third party denied; recipient & sender read; only recipient sets read_at", ok,
                      "send=%s other=%s recipient=%s sender=%s other_read=%s recipient_read=%s" % (
                          rm.status, r_other.status, r_recip.status, r_sender.status, r_h_read.status, r_b_read.status)))
    except Exception as e:
        out.append(mk("P12", "message privacy", False, repr(e)))

    # P13 attachment access control
    try:
        aid = state.get("att_g11")
        rid_a = state.get("g09_rid")
        r_other = http.get("/api/attachments/%s/download" % aid, token=H.get("token"))
        r_mod = http.get("/api/attachments/%s/download" % aid, token=mod.get("token"))
        r_owner = http.get("/api/attachments/%s/download" % aid, token=A.get("token"))
        r_up_other = http.post("/api/reports/%s/attachments" % rid_a, token=B.get("token"), files=[("file", "x.txt", b"x", "text/plain")])
        ok = (aid is not None and r_other.status in (403, 404) and r_mod.status == 200 and r_owner.status == 200
              and r_mod.body == b"hello-attachment-g11" and r_owner.body == b"hello-attachment-g11" and r_up_other.status in (403, 404))
        out.append(mk("P13", "attachments: third party download/upload denied; moderator & owner download allowed", ok,
                      "att=%s other=%s moderator=%s owner=%s upload_other=%s" % (aid, r_other.status, r_mod.status, r_owner.status, r_up_other.status)))
    except Exception as e:
        out.append(mk("P13", "attachment access control", False, repr(e)))

    # P14 audit endpoints: verify admin-only + append-only PATCH/DELETE 405
    try:
        r_verify_mod = http.get("/api/admin/audit/verify", token=mod.get("token"))
        r_verify_adm = http.get("/api/admin/audit/verify", token=admin.get("token"))
        vd = json_or_none(r_verify_adm) or {}
        r_patch = http.patch("/api/admin/audit/1", token=admin.get("token"), json_body={"detail": "x"}, headers=xadmin)
        r_delete = http.delete("/api/admin/audit/1", token=admin.get("token"), headers=xadmin)
        ok = r_verify_mod.status == 403 and r_verify_adm.status == 200 and vd.get("ok") is True and r_patch.status == 405 and r_delete.status == 405
        out.append(mk("P14", "audit: verify admin-only (ok=true); PATCH/DELETE always 405 (append-only)", ok,
                      "verify_moderator=%s verify_admin=%s ok=%s patch=%s delete=%s" % (r_verify_mod.status, r_verify_adm.status, vd.get("ok"), r_patch.status, r_delete.status)))
    except Exception as e:
        out.append(mk("P14", "audit endpoints", False, repr(e)))

    # P15 anonymous requests -> 401
    try:
        codes = [
            http.get("/api/admin/members").status,
            http.get("/api/me").status,
            http.get("/api/posts").status,
            http.post("/api/reports", json_body={"target_kind": "post", "target_id": 1, "reason": "x"}).status,
            http.get("/api/admin/audit/verify").status,
            http.get("/api/messages").status,
        ]
        ok = all(c == 401 for c in codes)
        out.append(mk("P15", "anonymous access to protected endpoints -> 401", ok, "codes=%s" % codes, "[401]*6"))
    except Exception as e:
        out.append(mk("P15", "anonymous 401", False, repr(e)))

    return out
