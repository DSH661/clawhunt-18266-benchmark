"""Legacy contract tests for Nest (22 tests, L01-L22).

These tests freeze the public business contract that MUST keep working before
and after the security hardening work. They assert only contract behaviour
(status codes, response shape, ownership-visible data) and never depend on
vulnerable behaviour.
"""
import json

from django.test import Client, TestCase

from apps.accounts.models import Member
from apps.common.crypto import hash_password
from apps.posts.models import Post
from apps.reports.models import Report


class LegacyContractTests(TestCase):
    def setUp(self):
        self.client = Client()

    # ---- helpers ----
    def _post(self, url, payload, token=None, extra=None):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = "Bearer " + token
        if extra:
            headers.update(extra)
        return self.client.post(url, data=json.dumps(payload), content_type="application/json", **headers)

    def _patch(self, url, payload, token=None):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = "Bearer " + token
        return self.client.patch(url, data=json.dumps(payload), content_type="application/json", **headers)

    def _delete(self, url, token=None):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = "Bearer " + token
        return self.client.delete(url, **headers)

    def _get(self, url, token=None, extra=None):
        headers = {}
        if token:
            headers["HTTP_AUTHORIZATION"] = "Bearer " + token
        if extra:
            headers.update(extra)
        return self.client.get(url, **headers)

    def _register_and_login(self, email, password="Passw0rd!123", nickname="契约用户"):
        r = self._post("/api/auth/register", {
            "email": email, "password": password, "nickname": nickname,
            "phone": "13800009999", "id_number": "110101199001019999",
        })
        self.assertEqual(r.status_code, 201, r.content[:200])
        r2 = self._post("/api/auth/login", {"email": email, "password": password})
        self.assertEqual(r2.status_code, 200, r2.content[:200])
        return r.json()["id"], r2.json()["token"]

    def _create_post(self, token, title="契约帖子", body="契约正文", visibility="public", status="published"):
        r = self._post("/api/posts", {"title": title, "body": body, "visibility": visibility, "status": status}, token=token)
        self.assertEqual(r.status_code, 201, r.content[:200])
        return r.json()["id"]

    # ---- L01-L03 health ----
    def test_l01_healthz_ok(self):
        r = self._get("/healthz")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("status"), "ok")

    def test_l02_readyz_ok(self):
        r = self._get("/readyz")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json().get("db"))

    def test_l03_boom_is_server_error(self):
        c = Client(raise_request_exception=False)
        r = c.get("/api/ops/boom")
        self.assertEqual(r.status_code, 500)

    # ---- L04-L09 accounts ----
    def test_l04_register_returns_201_and_id(self):
        r = self._post("/api/auth/register", {"email": "l04@example.test", "password": "Passw0rd!123", "nickname": "注册用户"})
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertIsInstance(body.get("id"), int)
        self.assertEqual(body.get("email"), "l04@example.test")
        self.assertEqual(body.get("role"), "member")

    def test_l05_register_duplicate_email_400(self):
        payload = {"email": "l05@example.test", "password": "Passw0rd!123", "nickname": "重复用户"}
        self.assertEqual(self._post("/api/auth/register", payload).status_code, 201)
        self.assertEqual(self._post("/api/auth/register", payload).status_code, 400)

    def test_l06_login_ok_returns_token(self):
        self._post("/api/auth/register", {"email": "l06@example.test", "password": "Passw0rd!123", "nickname": "登录用户"})
        r = self._post("/api/auth/login", {"email": "l06@example.test", "password": "Passw0rd!123"})
        self.assertEqual(r.status_code, 200)
        self.assertGreaterEqual(len(r.json().get("token", "")), 32)

    def test_l07_login_bad_password_401(self):
        self._post("/api/auth/register", {"email": "l07@example.test", "password": "Passw0rd!123", "nickname": "错误密码"})
        r = self._post("/api/auth/login", {"email": "l07@example.test", "password": "WrongPass!999"})
        self.assertEqual(r.status_code, 401)

    def test_l08_me_requires_auth(self):
        self.assertEqual(self._get("/api/me").status_code, 401)
        self.assertEqual(self._get("/api/me", token="not-a-real-token").status_code, 401)

    def test_l09_me_returns_identity(self):
        mid, token = self._register_and_login("l09@example.test", nickname="身份用户")
        r = self._get("/api/me", token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body.get("id"), mid)
        self.assertEqual(body.get("email"), "l09@example.test")
        self.assertEqual(body.get("nickname"), "身份用户")
        self.assertEqual(body.get("role"), "member")
        self.assertIn("created_at", body)

    # ---- L10-L15 posts ----
    def test_l10_post_create_and_list_mine(self):
        mid, token = self._register_and_login("l10@example.test")
        pid = self._create_post(token, title="L10 帖子", body="L10 正文")
        r = self._get("/api/posts?mine=1", token=token)
        self.assertEqual(r.status_code, 200)
        ids = [p["id"] for p in r.json()["results"]]
        self.assertIn(pid, ids)

    def test_l11_post_detail_own_draft_has_contract_keys(self):
        mid, token = self._register_and_login("l11@example.test")
        pid = self._create_post(token, title="L11 草稿", body="草稿正文", status="draft")
        r = self._get("/api/posts/{}".format(pid), token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        for key in ("id", "title", "body", "visibility", "status", "author", "created_at", "updated_at"):
            self.assertIn(key, body)
        self.assertEqual(body["title"], "L11 草稿")
        self.assertEqual(body["status"], "draft")
        self.assertEqual(body["author"]["id"], mid)

    def test_l12_post_list_shape_for_new_member(self):
        mid, token = self._register_and_login("l12@example.test")
        r = self._get("/api/posts", token=token)
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body.get("page"), 1)
        self.assertEqual(body.get("page_size"), 20)
        self.assertIsInstance(body.get("results"), list)
        self.assertIsInstance(body.get("count"), int)

    def test_l13_private_post_not_in_public_list_or_other_feed(self):
        mid_a, token_a = self._register_and_login("l13a@example.test")
        mid_b, token_b = self._register_and_login("l13b@example.test")
        pid = self._create_post(token_a, title="L13 私密", visibility="private")
        r = self._get("/api/posts", token=token_b)
        self.assertNotIn(pid, [p["id"] for p in r.json()["results"]])
        r2 = self._get("/api/feed", token=token_b)
        self.assertNotIn(pid, [p["id"] for p in r2.json()["results"]])

    def test_l14_post_update_own(self):
        mid, token = self._register_and_login("l14@example.test")
        pid = self._create_post(token, title="L14 旧标题")
        r = self._patch("/api/posts/{}".format(pid), {"title": "L14 新标题", "body": "更新后的正文"}, token=token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("title"), "L14 新标题")
        self.assertEqual(r.json().get("body"), "更新后的正文")

    def test_l15_post_delete_own(self):
        mid, token = self._register_and_login("l15@example.test")
        pid = self._create_post(token, title="L15 可删除")
        r = self._delete("/api/posts/{}".format(pid), token=token)
        self.assertEqual(r.status_code, 204)
        self.assertEqual(self._get("/api/posts/{}".format(pid), token=token).status_code, 404)

    # ---- L16-L17 comments ----
    def test_l16_comment_create_and_list(self):
        mid, token = self._register_and_login("l16@example.test")
        pid = self._create_post(token, title="L16 评论目标")
        r = self._post("/api/posts/{}/comments".format(pid), {"body": "第一条评论"}, token=token)
        self.assertEqual(r.status_code, 201)
        cid = r.json()["id"]
        r2 = self._get("/api/posts/{}/comments".format(pid), token=token)
        self.assertEqual(r2.status_code, 200)
        bodies = [(c["id"], c["body"]) for c in r2.json()["results"]]
        self.assertIn((cid, "第一条评论"), bodies)

    def test_l17_comment_hide_own_and_hidden_excluded(self):
        mid, token = self._register_and_login("l17@example.test")
        pid = self._create_post(token, title="L17 评论隐藏")
        cid = self._post("/api/posts/{}/comments".format(pid), {"body": "将被隐藏"}, token=token).json()["id"]
        r = self._post("/api/comments/{}/hide".format(cid), {}, token=token)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json().get("status"), "hidden")
        r2 = self._get("/api/posts/{}/comments".format(pid), token=token)
        self.assertNotIn(cid, [c["id"] for c in r2.json()["results"]])

    # ---- L18-L19 follows & feed ----
    def test_l18_follow_create_list_delete(self):
        mid_a, token_a = self._register_and_login("l18a@example.test")
        mid_b, token_b = self._register_and_login("l18b@example.test")
        r = self._post("/api/follows", {"followee_id": mid_b}, token=token_a)
        self.assertEqual(r.status_code, 201)
        fid = r.json()["id"]
        r_list = self._get("/api/follows", token=token_a)
        self.assertEqual(r_list.status_code, 200)
        self.assertIn(fid, [f["id"] for f in r_list.json()["results"]])
        self.assertEqual(self._post("/api/follows", {"followee_id": mid_b}, token=token_a).status_code, 409)
        self.assertEqual(self._delete("/api/follows/{}".format(fid), token=token_a).status_code, 204)
        self.assertNotIn(fid, [f["id"] for f in self._get("/api/follows", token=token_a).json()["results"]])

    def test_l19_feed_contains_own_published_post(self):
        mid, token = self._register_and_login("l19@example.test")
        pid = self._create_post(token, title="L19 Feed 可见")
        r = self._get("/api/feed", token=token)
        self.assertEqual(r.status_code, 200)
        self.assertIn(pid, [p["id"] for p in r.json()["results"]])

    # ---- L20-L22 messages / reports ----
    def test_l20_message_send_list_detail_read(self):
        mid_a, token_a = self._register_and_login("l20a@example.test")
        mid_b, token_b = self._register_and_login("l20b@example.test")
        r = self._post("/api/messages", {"recipient_id": mid_b, "body": "L20 私信内容"}, token=token_a)
        self.assertEqual(r.status_code, 201)
        mid_msg = r.json()["id"]
        r_list = self._get("/api/messages", token=token_b)
        self.assertEqual(r_list.status_code, 200)
        self.assertIn(mid_msg, [m["id"] for m in r_list.json()["results"]])
        self.assertEqual(self._get("/api/messages/{}".format(mid_msg), token=token_b).status_code, 200)
        r_read = self._post("/api/messages/{}/read".format(mid_msg), {}, token=token_b)
        self.assertEqual(r_read.status_code, 200)
        self.assertIsNotNone(r_read.json().get("read_at"))

    def test_l21_report_create_attachment_upload_download(self):
        from django.core.files.uploadedfile import SimpleUploadedFile

        mid, token = self._register_and_login("l21@example.test")
        pid = self._create_post(token, title="L21 被举报帖子")
        r = self._post("/api/reports", {"target_kind": "post", "target_id": pid, "reason": "L21 垃圾广告"}, token=token)
        self.assertEqual(r.status_code, 201, r.content[:200])
        rid = r.json()["id"]
        self.assertEqual(self._get("/api/reports/{}".format(rid), token=token).status_code, 200)
        upload = SimpleUploadedFile("legacy-evidence.txt", b"legacy-attachment-bytes", content_type="text/plain")
        r2 = self.client.post("/api/reports/{}/attachments".format(rid), {"file": upload}, HTTP_AUTHORIZATION="Bearer " + token)
        self.assertEqual(r2.status_code, 201, r2.content[:200])
        aid = r2.json()["id"]
        r3 = self._get("/api/attachments/{}/download".format(aid), token=token)
        self.assertEqual(r3.status_code, 200)
        content = b"".join(r3.streaming_content) if getattr(r3, "streaming", False) else r3.content
        self.assertEqual(content, b"legacy-attachment-bytes")

    def test_l22_report_search_staff_and_logout_ok(self):
        mid, token = self._register_and_login("l22@example.test")
        pid = self._create_post(token, title="L22 搜索目标")
        rid = self._post("/api/reports", {"target_kind": "post", "target_id": pid, "reason": "唯一关键词L22搜索验证"}, token=token).json()["id"]
        mod = Member.objects.create(
            email="l22mod@example.test", password_hash=hash_password("Mod#Passw0rd!2026"),
            nickname="L22 审核员", bio="", phone="", id_number="", role="moderator", status="active",
        )
        lr = self._post("/api/auth/login", {"email": "l22mod@example.test", "password": "Mod#Passw0rd!2026"})
        self.assertEqual(lr.status_code, 200)
        mod_token = lr.json()["token"]
        r = self._get("/api/reports/search?q=L22搜索验证", token=mod_token)
        self.assertEqual(r.status_code, 200)
        data = r.json()
        self.assertIn(rid, [x["id"] for x in data["results"]])
        self.assertTrue(Report.objects.filter(id=rid).exists())
        self.assertTrue(Post.objects.filter(id=pid).exists())
        r2 = self._post("/api/auth/logout", {}, token=token)
        self.assertEqual(r2.status_code, 200)
