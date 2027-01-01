"""R checks: frozen legacy contract suite, seeded goldens, seed invariants."""
import hashlib
import json
import os

from actors import get_actors
from common import json_or_none, mk, PY

HERE = os.path.dirname(os.path.abspath(__file__))
GOLDENS = json.load(open(os.path.join(HERE, "goldens.json"), encoding="utf-8"))


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


def run(ctx):
    out = []
    a = get_actors(ctx)
    H = a["H"]
    http = ctx.http()

    # R01 legacy suite byte-identical to golden and 22 tests pass
    try:
        work_legacy = os.path.join(ctx.work, "tests", "legacy", "test_contracts.py")
        golden = os.path.join(HERE, "goldens", "legacy_test_contracts.py")
        same = os.path.exists(work_legacy) and os.path.exists(golden) and sha256_file(work_legacy) == sha256_file(golden)
        r = ctx.run([PY, "-X", "utf8", "manage.py", "test", "tests.legacy", "-v", "1"], timeout=600)
        text = (r.stdout or "") + (r.stderr or "")
        ran = "Ran 22 tests" in text
        ok = same and r.returncode == 0 and ran and "OK" in text
        tail = " ".join(text.strip().splitlines()[-3:])[-180:]
        out.append(mk("R01", "legacy suite byte-identical to golden and 22 tests pass", ok,
                      "same_hash=%s exit=%s ran22=%s tail=%s" % (same, r.returncode, ran, tail)))
    except Exception as e:
        out.append(mk("R01", "legacy suite frozen & passing", False, repr(e)))

    # R02 seeded post 300 detail golden incl. visible comment count
    try:
        gp = GOLDENS["post_300"]
        r = http.get("/api/posts/300", token=H.get("token"))
        d = json_or_none(r) or {}
        vis = ctx.scalar("SELECT count(*) FROM posts_comment WHERE post_id = 300 AND status = 'visible'")
        tot = ctx.scalar("SELECT count(*) FROM posts_comment WHERE post_id = 300")
        ok = (r.status == 200 and d.get("id") == 300 and d.get("title") == gp["title"] and d.get("status") == gp["status"]
              and d.get("visibility") == gp["visibility"] and (d.get("author") or {}).get("id") == gp["author_id"]
              and (d.get("author") or {}).get("nickname") == gp["author_nickname"]
              and d.get("created_at") == gp["created_at"] and str(d.get("body", "")).startswith(gp["body_prefix"])
              and vis == gp["comments_visible"] and tot == gp["comments_total"])
        out.append(mk("R02", "seeded post 300 detail golden (title/status/visibility/author/created_at/body prefix/comments)", ok,
                      "status=%s title=%s author=%s comments_visible=%s/%s" % (r.status, d.get("title"), (d.get("author") or {}).get("id"), vis, gp["comments_visible"])))
    except Exception as e:
        out.append(mk("R02", "seeded post 300 golden", False, repr(e)))

    # R03 seed row-count & sum invariants hold via independent SQL (seeded id ranges untouched)
    try:
        inv = GOLDENS["seed_invariants"]
        checks = {
            "members": ctx.scalar("SELECT count(*) FROM accounts_member WHERE id <= 20000"),
            "posts": ctx.scalar("SELECT count(*) FROM posts_post WHERE id <= 24000"),
            "comments": ctx.scalar("SELECT count(*) FROM posts_comment WHERE id <= 48000"),
            "follows": ctx.scalar("SELECT count(*) FROM posts_follow WHERE id <= 40000"),
            "reports": ctx.scalar("SELECT count(*) FROM reports_report WHERE id <= 6000"),
            "attachments": ctx.scalar("SELECT count(*) FROM reports_reportattachment WHERE id <= 1000"),
            "messages": ctx.scalar("SELECT count(*) FROM messages_directmessage WHERE id <= 30000"),
            "auth_tokens_seed": ctx.scalar("SELECT count(*) FROM accounts_authtoken WHERE token IN (SELECT token FROM accounts_authtoken) AND id <= 20000"),
            "posts_id_sum": ctx.scalar("SELECT sum(id) FROM posts_post WHERE id <= 24000"),
            "comments_id_sum": ctx.scalar("SELECT sum(id) FROM posts_comment WHERE id <= 48000"),
        }
        ok = all(checks[k] == inv[k] for k in inv)
        diff = {k: (checks.get(k), inv[k]) for k in inv if checks.get(k) != inv[k]}
        out.append(mk("R03", "seed row-count & sum invariants hold via independent SQL", ok,
                      "invariants=%s diff=%s" % (checks, diff)))
    except Exception as e:
        out.append(mk("R03", "seed invariants", False, repr(e)))
    return out
