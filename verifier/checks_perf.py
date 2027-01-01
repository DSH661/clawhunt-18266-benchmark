"""F checks: latency, SQL budget (PG log), index usage (EXPLAIN), concurrency."""
import threading
import time

from actors import get_actors
from common import json_or_none, mk, p95


def run(ctx):
    out = []
    a = get_actors(ctx)
    A, B, H = a["A"], a["B"], a["H"]
    http = ctx.http()
    state = ctx.state

    # F01 GET /api/me p95 <= 400 ms over 25 samples
    try:
        times = []
        codes = []
        for i in range(25):
            t0 = time.perf_counter()
            r = http.get("/api/me?sample=%d" % i, token=A.get("token"))
            times.append((time.perf_counter() - t0) * 1000.0)
            codes.append(r.status)
        p = p95(times)
        ok = p <= 400.0 and all(c == 200 for c in codes)
        out.append(mk("F01", "GET /api/me p95 <= 400 ms over 25 distinct-URL samples", ok,
                      "p95_ms=%.1f max_ms=%.1f codes=%s" % (p, max(times), sorted(set(codes)))))
    except Exception as e:
        out.append(mk("F01", "GET /api/me latency", False, repr(e)))

    # F02 SQL budget: /api/me <= 5 and /api/feed <= 8 statements (wire-protocol counter)
    try:
        before1 = ctx.query_count()
        r1 = http.get("/api/me?sqlbudget=1", token=A.get("token"))
        n1 = ctx.query_count() - before1
        before2 = ctx.query_count()
        r2 = http.get("/api/feed?sqlbudget=2", token=H.get("token"))
        n2 = ctx.query_count() - before2
        ok = r1.status == 200 and r2.status == 200 and 1 <= n1 <= 5 and 1 <= n2 <= 8
        out.append(mk("F02", "SQL budget: /api/me <= 5 and /api/feed <= 8 statements (wire-protocol counter)", ok,
                      "me_statements=%s feed_statements=%s status=%s/%s" % (n1, n2, r1.status, r2.status)))
    except Exception as e:
        out.append(mk("F02", "SQL budget", False, repr(e)))

    # F03 EXPLAIN token lookup uses an index (no Seq Scan)
    try:
        sample_token = "f" * 64
        rows = ctx.query("EXPLAIN SELECT id FROM accounts_authtoken WHERE token = %s", [sample_token])
        plan = "\n".join(r[0] for r in rows)
        ok = ("Index" in plan) and ("Seq Scan" not in plan)
        out.append(mk("F03", "EXPLAIN token lookup uses an index (no Seq Scan)", ok, " | ".join(plan.splitlines()[:4])[:260]))
    except Exception as e:
        out.append(mk("F03", "EXPLAIN token lookup", False, repr(e)))

    # F04 EXPLAIN public feed query uses an index (no Seq Scan / no Sort)
    try:
        rows = ctx.query(
            "EXPLAIN SELECT id FROM posts_post WHERE status = 'published' AND visibility = 'public' "
            "ORDER BY created_at DESC, id DESC LIMIT 20"
        )
        plan = "\n".join(r[0] for r in rows)
        ok = ("Index" in plan) and ("Seq Scan" not in plan) and ("Sort" not in plan)
        out.append(mk("F04", "EXPLAIN public feed page uses an index (no Seq Scan, no Sort)", ok, " | ".join(plan.splitlines()[:4])[:260]))
    except Exception as e:
        out.append(mk("F04", "EXPLAIN feed query", False, repr(e)))

    # F05 concurrency 8 threads x 10 requests: own reads 200, admin spoof 403, cross-user private post 403/404, no 5xx
    try:
        p01 = state.get("p01_pid")
        tokens = [H.get("token"), A.get("token"), B.get("token")]
        results = []
        lock = threading.Lock()

        def worker(idx):
            h = ctx.new_session()
            local = []
            for j in range(10):
                mode = (idx + j) % 3
                if mode == 0:
                    tok = tokens[(idx + j) % len(tokens)]
                    r = h.get("/api/me?c=%d-%d" % (idx, j), token=tok)
                    local.append(("own", r.status))
                elif mode == 1:
                    r = h.get("/api/admin/members", token=A.get("token"), headers={"X-Admin": "1"})
                    local.append(("admin_spoof", r.status))
                else:
                    r = h.get("/api/posts/%s" % p01, token=B.get("token"))
                    local.append(("cross_private", r.status))
            with lock:
                results.extend(local)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=120)
        own_bad = [c for k, c in results if k == "own" and c != 200]
        admin_bad = [c for k, c in results if k == "admin_spoof" and c != 403]
        cross_bad = [c for k, c in results if k == "cross_private" and c not in (403, 404)]
        five_xx = [c for _, c in results if c >= 500 or c == 0]
        ok = len(results) == 80 and not own_bad and not admin_bad and not cross_bad and not five_xx
        out.append(mk("F05", "concurrency 8x10: own reads 200, admin spoof 403, cross-user private post 403/404, no 5xx", ok,
                      "n=%s own_bad=%s admin_bad=%s cross_bad=%s 5xx=%s" % (len(results), own_bad[:3], admin_bad[:3], cross_bad[:3], five_xx[:3])))
    except Exception as e:
        out.append(mk("F05", "concurrency", False, repr(e)))
    return out
