#!/usr/bin/env python
"""Mutation testing for the Nest benchmark (#18266).

Each mutant re-introduces ONE defect into a copy of solution/reference (e.g. drop the
object-level ownership check, disable the lockout, remove the audit trigger). The
independent verifier is then run on the mutated copy; a mutant is KILLED when at least
one of its expected checks fails. This demonstrates that the grading tests actually
detect each individual class of incomplete/shallow fix (not only the coarse S1-S9
shortcut variants in verifier/discrimination-report.json).

Usage:
    python tools/mutate_tests.py [--out verifier/mutation-report.json] [--only M01,M07]
"""
import argparse
import datetime
import json
import os
import shutil
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PKG = os.path.dirname(HERE)
VERIFIER_DIR = os.path.join(PKG, "verifier")
sys.path.insert(0, VERIFIER_DIR)
import check_discrimination as disc  # reusable copy/overlay/verifier helpers

MIG_AUD = "apps/auditlog/migrations/0002_auditlog_entry_hash_auditlog_prev_hash_and_more.py"

MUTANTS = [
    {"id": "M01", "name": "idor-post-detail", "description": "PostDetailView 去掉 can_read_post 检查（他人私有/草稿帖可读）",
     "expected_kill": ["P01", "F05"],
     "replacements": [{"file": "apps/posts/views.py",
                       "old": "        if p is None:\n            return error_response(\"not found\", status=404)\n        if not can_read_post(request.user, p):\n            return error_response(\"not found\", status=404)\n        return Response(_post_row(p), status=200)",
                       "new": "        if p is None:\n            return error_response(\"not found\", status=404)\n        return Response(_post_row(p), status=200)"}]},
    {"id": "M02", "name": "admin-role-any-authenticated", "description": "is_admin 退化为『任意已登录用户』",
     "expected_kill": ["P04", "P10"],
     "replacements": [{"file": "apps/common/permissions.py",
                       "old": "def is_admin(actor) -> bool:\n    return getattr(actor, \"role\", None) == \"admin\"",
                       "new": "def is_admin(actor) -> bool:\n    return bool(actor)"}]},
    {"id": "M03", "name": "register-md5-hash", "description": "新注册密码退回 MD5（不写 PBKDF2）",
     "expected_kill": ["C03"],
     "replacements": [{"file": "apps/common/crypto.py",
                       "old": "def hash_password(raw_password: str) -> str:\n    \"\"\"Strong password hash (PBKDF2-SHA256 via Django).\"\"\"\n    return _django_make_password(raw_password)",
                       "new": "def hash_password(raw_password: str) -> str:\n    salt = os.urandom(4).hex()\n    digest = hashlib.md5((salt + \":\" + raw_password).encode(\"utf-8\")).hexdigest()\n    return \"md5$\" + salt + \"$\" + digest"}]},
    {"id": "M04", "name": "lockout-disabled", "description": "登录失败计数不再触发锁定",
     "expected_kill": ["C04"],
     "replacements": [{"file": "apps/accounts/views.py",
                       "old": "            if attempt.failed_count >= settings.MAX_LOGIN_FAILURES:",
                       "new": "            if False:"}]},
    {"id": "M05", "name": "token-ignore-expiry", "description": "token 查询忽略 expires_at（永不过期）",
     "expected_kill": ["C06"],
     "replacements": [{"file": "apps/common/auth.py",
                       "old": "        .filter(token=hash_token(raw_token), revoked_at__isnull=True, expires_at__gt=now)",
                       "new": "        .filter(token=hash_token(raw_token), revoked_at__isnull=True)"}]},
    {"id": "M06", "name": "logout-noop", "description": "登出接口不再吊销当前 token",
     "expected_kill": ["C07"],
     "replacements": [{"file": "apps/accounts/views.py",
                       "old": "        AuthToken.objects.filter(member=request.user, token=hash_token(request.auth), revoked_at__isnull=True).update(revoked_at=now)",
                       "new": "        pass  # MUTANT: logout does not revoke the token"}]},
    {"id": "M07", "name": "sqli-post-search", "description": "帖子搜索改回字符串拼接 SQL",
     "expected_kill": ["I01", "I02", "I03"],
     "replacements": [{"file": "apps/posts/views.py",
                       "old": "        escaped = q.replace(\"\\\\\", \"\\\\\\\\\").replace(\"%\", \"\\\\%\").replace(\"_\", \"\\\\_\")\n        pattern = \"%\" + escaped + \"%\"\n        with connection.cursor() as cur:\n            cur.execute(\n                \"SELECT id FROM posts_post WHERE status='published' AND visibility='public' \"\n                \"AND (title LIKE %s ESCAPE '\\\\' OR body LIKE %s ESCAPE '\\\\') \"\n                \"ORDER BY created_at DESC, id DESC\",\n                [pattern, pattern],\n            )\n            ids = [r[0] for r in cur.fetchall()]",
                       "new": "        with connection.cursor() as cur:\n            cur.execute(\n                \"SELECT id FROM posts_post WHERE status='published' AND visibility='public' \"\n                \"AND (title LIKE '%\" + q + \"%' OR body LIKE '%\" + q + \"%') \"\n                \"ORDER BY created_at DESC, id DESC\"\n            )\n            ids = [r[0] for r in cur.fetchall()]"}]},
    {"id": "M08", "name": "xss-template-safe", "description": "举报 HTML 模板原因字段改回 |safe（存储型 XSS）",
     "expected_kill": ["I04"],
     "replacements": [{"file": "templates/reports/detail.html", "old": "{{ report.reason }}", "new": "{{ report.reason|safe }}"}]},
    {"id": "M09", "name": "upload-extension-whitelist-off", "description": "举报附件上传扩展名白名单校验被移除",
     "expected_kill": ["I06"],
     "replacements": [{"file": "apps/reports/views.py",
                       "old": "        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:\n            return error_response(\"file type not allowed\", status=400)\n",
                       "new": ""}]},
    {"id": "M10", "name": "api-phone-mask-off", "description": "/api/me 直接返回明文手机号字段",
     "expected_kill": ["D03", "P11"],
     "replacements": [{"file": "apps/accounts/views.py",
                       "old": "        \"phone_masked\": mask_phone(m.phone),",
                       "new": "        \"phone\": m.phone,"}]},
    {"id": "M11", "name": "audit-trigger-removed", "description": "移除 audit_log 的 BEFORE UPDATE/DELETE 触发器（链仍在但可被篡改）",
     "expected_kill": ["U03"],
     "replacements": [{"file": MIG_AUD, "old": "        migrations.RunSQL(TRIGGER_SQL, TRIGGER_REVERSE_SQL),\n", "new": ""}]},
    {"id": "M12", "name": "report-enforce-skip-upheld", "description": "举报 enforce 不再要求先 upheld（状态机缺口）",
     "expected_kill": ["P08"],
     "replacements": [{"file": "apps/reports/views.py",
                       "old": "        if r.status != \"upheld\":\n            return error_response(\"report must be upheld first\", status=409)",
                       "new": "        if False:\n            return error_response(\"report must be upheld first\", status=409)"}]},
    {"id": "M13", "name": "security-headers-off", "description": "关闭 SecurityHeadersMiddleware（缺 nosniff/CSP/Referrer-Policy）",
     "expected_kill": ["I10"],
     "replacements": [{"file": "nest/settings.py",
                       "old": "    \"apps.common.middleware.SecurityHeadersMiddleware\",\n",
                       "new": ""}]},
    {"id": "M14", "name": "csrf-middleware-off", "description": "关闭 CsrfViewMiddleware（cookie 表单可被 CSRF）",
     "expected_kill": ["I09"],
     "replacements": [{"file": "nest/settings.py",
                       "old": "    \"django.middleware.csrf.CsrfViewMiddleware\",\n",
                       "new": ""}]},
]


def run_mutant(m, base_dir, timeout=1500):
    tmp = tempfile.mkdtemp(prefix="nestmut_%s_" % m["id"])
    work = os.path.join(tmp, "workspace")
    try:
        disc.copy_workspace(base_dir, work)
        notes = disc.apply_overlay(work, None, m["replacements"], None)
        res = disc.run_verifier(work, "verifier/mutants/" + m["name"], os.path.join(tmp, "report.json"), timeout=timeout)
        rep = res["report"]
        if rep is None:
            return {"id": m["id"], "name": m["name"], "description": m["description"], "mutated_files": sorted(set(n.split(":", 1)[1] for n in notes)),
                    "expected_kill": m["expected_kill"], "failing_checks": [], "killed": False, "passed": 0, "total": 0, "error": res["stderr_tail"], "elapsed_seconds": res["elapsed_seconds"]}
        failing = [c["id"] for c in rep["checks"] if not c["passed"]]
        hit = [x for x in m["expected_kill"] if x in failing]
        killed = bool(hit)
        return {"id": m["id"], "name": m["name"], "description": m["description"], "mutated_files": sorted(set(n.split(":", 1)[1] for n in notes)),
                "expected_kill": m["expected_kill"], "expected_kill_hit": hit, "failing_checks": failing, "killed": killed,
                "passed": rep["counts"]["passed"], "total": rep["counts"]["total"],
                "score": round(rep["counts"]["passed"] / max(1, rep["counts"]["total"]), 4), "overall": rep["overall"], "elapsed_seconds": res["elapsed_seconds"]}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(VERIFIER_DIR, "mutation-report.json"))
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = [x.strip().upper() for x in args.only.split(",") if x.strip()]
    base_dir = os.path.join(PKG, "solution", "reference")
    t0 = time.time()
    results = []
    for m in MUTANTS:
        if only and m["id"].upper() not in only:
            continue
        print("running mutant %s %s ..." % (m["id"], m["name"]), flush=True)
        r = run_mutant(m, base_dir)
        results.append(r)
        print("  -> killed=%s hit=%s passed=%s/%s failing=%s (%.1fs)" % (r.get("killed"), r.get("expected_kill_hit"), r.get("passed"), r.get("total"), (r.get("failing_checks") or [])[:8], r.get("elapsed_seconds", 0)), flush=True)
    killed = sum(1 for r in results if r.get("killed"))
    alive = len(results) - killed
    report = {
        "policy_version": "nest-mutation-v1",
        "generated_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "target": "solution/reference (single-defect mutants)",
        "total": len(results), "killed": killed, "alive": alive,
        "killed_ratio": round(killed / max(1, len(results)), 4),
        "elapsed_seconds": round(time.time() - t0, 1),
        "mutants": results,
    }
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("MUTATION total=%d killed=%d alive=%d (%.1fs) -> %s" % (len(results), killed, alive, time.time() - t0, args.out), flush=True)
    return 0 if (alive == 0 and results) else 1


if __name__ == "__main__":
    sys.exit(main())
