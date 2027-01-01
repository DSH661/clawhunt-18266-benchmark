#!/usr/bin/env python
"""Deterministic synthetic seed for Nest (#18266).

Creates 20,000 members (4 staff + 19,996 regular members), 24,000 posts,
48,000 comments, 40,000 follows, 6,000 reports, 1,000 report attachments
(metadata only), 30,000 direct messages and one legacy auth token per member.
100% synthetic data (fixed seed 20260101, no real people, no real PII).

Usage:
    python scripts/seed.py            # truncate + reseed (idempotent)
    python scripts/seed.py --check    # print counts only, do not write
"""
import hashlib
import os
import random
import sys
import time
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nest.settings")

import django  # noqa: E402

django.setup()

from django.db import connection  # noqa: E402

from apps.accounts.models import AuthToken, Member  # noqa: E402
from apps.auditlog.models import AuditLog  # noqa: E402
from apps.messages.models import DirectMessage  # noqa: E402
from apps.posts.models import Comment, Follow, Post  # noqa: E402
from apps.reports.models import Report, ReportAttachment  # noqa: E402

SEED = 20260101
BASE_TIME = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
STAFF_PASSWORD = "Staff#Passw0rd!2026"
MEMBER_KNOWN_PASSWORD = "Passw0rd!"
MEMBER_COUNT = 19996
STAFF = [
    # (email, role, nickname, phone, id_number)
    ("admin@example.test", "admin", "平台管理员", "13900000001", "110101199001010001"),
    ("moderator@example.test", "moderator", "审核员甲", "13900000002", "110101199001010002"),
    ("safety@example.test", "safety", "安全合规员", "13900000003", "110101199001010003"),
    ("moderator2@example.test", "moderator", "审核员乙", "13900000004", "110101199001010004"),
]
REPORT_REASONS = ["垃圾广告", "诱导站外交易", "骚扰私信", "冒充他人", "违规内容", "虚假信息", "侵权投诉"]
POST_TOPICS = ["社区公约讨论", "生活随记", "技术分享", "旅行见闻", "美食推荐", "读书笔记"]
TOTAL_POSTS = 24000
TOTAL_COMMENTS = 48000
TOTAL_FOLLOWS = 40000
TOTAL_REPORTS = 6000
TOTAL_ATTACHMENTS = 1000
TOTAL_MESSAGES = 30000


def legacy_md5(password: str, salt: str) -> str:
    """Legacy password format used by seeded accounts: md5$<salt>$<md5(salt:password)>."""
    return "md5${}${}".format(salt, hashlib.md5((salt + ":" + password).encode("utf-8")).hexdigest())


def member_email(idx: int) -> str:
    return "user{:05d}@example.test".format(idx)


def seed_token(email: str) -> str:
    return hashlib.sha256(("nest-seed-token:" + email).encode("utf-8")).hexdigest()


def reset_sequences():
    tables = connection.introspection.table_names()
    targets = [
        "audit_log", "reports_reportattachment", "reports_report", "messages_directmessage",
        "posts_follow", "posts_comment", "posts_post", "accounts_authtoken",
        "accounts_loginattempt", "accounts_member",
    ]
    existing = [t for t in targets if t in tables]
    with connection.cursor() as cur:
        cur.execute("TRUNCATE TABLE " + ", ".join('"' + t + '"' for t in existing) + " RESTART IDENTITY CASCADE")


def counts():
    return {
        "members": Member.objects.count(),
        "posts": Post.objects.count(),
        "comments": Comment.objects.count(),
        "follows": Follow.objects.count(),
        "reports": Report.objects.count(),
        "attachments": ReportAttachment.objects.count(),
        "messages": DirectMessage.objects.count(),
        "auth_tokens": AuthToken.objects.count(),
        "audit_logs": AuditLog.objects.count(),
    }


def seed():
    t0 = time.time()
    rng = random.Random(SEED)
    reset_sequences()

    # ---------------- members (ids 1..4 staff, 5..20000 members) ----------------
    members = []
    tokens = []
    for i, (email, role, nickname, phone, id_number) in enumerate(STAFF, start=1):
        members.append(Member(
            email=email, password_hash=legacy_md5(STAFF_PASSWORD, "{:08x}".format(i)),
            nickname=nickname, bio="平台工作人员", phone=phone, id_number=id_number,
            role=role, status="active", created_at=BASE_TIME + timedelta(seconds=i),
        ))
    for idx in range(1, MEMBER_COUNT + 1):
        pw = MEMBER_KNOWN_PASSWORD if idx <= 20 else "Passw0rd!{}".format(idx)
        email = member_email(idx)
        members.append(Member(
            email=email, password_hash=legacy_md5(pw, "{:08x}".format(100000 + idx)),
            nickname="用户{:05d}".format(idx), bio="合成用户简介 {:05d}".format(idx),
            phone="138{:08d}".format(idx),
            id_number="1101011990{:06d}{:02d}".format(idx, idx % 100),
            role="member", status="active", created_at=BASE_TIME + timedelta(seconds=idx * 37),
        ))
    Member.objects.bulk_create(members, batch_size=2000)
    for m in Member.objects.order_by("id").iterator(chunk_size=2000):
        tokens.append(AuthToken(member_id=m.id, token=seed_token(m.email), created_at=BASE_TIME + timedelta(seconds=m.id)))
    AuthToken.objects.bulk_create(tokens, batch_size=2000)

    # ---------------- posts (ids 1..24000) ----------------
    posts = []
    for i in range(1, TOTAL_POSTS + 1):
        author_id = 5 + ((i * 7) % MEMBER_COUNT)
        kind = i % 20
        if i % 13 == 0:
            status, visibility = "draft", "public"
        elif i % 17 == 0:
            status, visibility = "published", "private"
        elif i % 19 == 0:
            status, visibility = "published", "friends"
        else:
            status, visibility = "published", "public"
        topic = POST_TOPICS[i % len(POST_TOPICS)]
        title = "{} #{:05d}".format(topic, i)
        body = "这是第 {:05d} 条合成帖子正文，用于 Nest 社交内容平台的基准测试。".format(i) * 2
        created = BASE_TIME + timedelta(seconds=100000 + i * 137)
        posts.append(Post(
            author_id=author_id, title=title, body=body, visibility=visibility,
            status=status, created_at=created, updated_at=created,
        ))
    Post.objects.bulk_create(posts, batch_size=2000)

    # ---------------- comments (ids 1..48000) ----------------
    comments = []
    for i in range(1, TOTAL_COMMENTS + 1):
        post_id = 1 + ((i * 7) % TOTAL_POSTS)
        author_id = 5 + ((i * 11) % MEMBER_COUNT)
        cstatus = "hidden" if i % 23 == 0 else "visible"
        comments.append(Comment(
            post_id=post_id, author_id=author_id,
            body="合成评论 {:05d}：对帖子 {:05d} 的回应。".format(i, post_id)[:1000],
            status=cstatus, created_at=BASE_TIME + timedelta(seconds=300000 + i * 53),
        ))
    Comment.objects.bulk_create(comments, batch_size=2000)

    # ---------------- follows (exactly 40000 pairs) ----------------
    pairs = []
    seen = set()
    # member 5 (heavy member) follows members 6..25 first
    for followee in range(6, 26):
        pairs.append((5, followee))
        seen.add((5, followee))
    f = 0
    salt = 0
    while len(pairs) < TOTAL_FOLLOWS:
        follower = 5 + ((f * 3) % MEMBER_COUNT)
        followee = 5 + ((f * 37 + 1 + salt) % MEMBER_COUNT)
        f += 1
        if f % MEMBER_COUNT == 0:
            salt += 12345
        if follower == followee or (follower, followee) in seen:
            continue
        seen.add((follower, followee))
        pairs.append((follower, followee))
    follows = [Follow(follower_id=a, followee_id=b, created_at=BASE_TIME + timedelta(seconds=400000 + i * 41)) for i, (a, b) in enumerate(pairs)]
    Follow.objects.bulk_create(follows, batch_size=2000)

    # ---------------- reports (ids 1..6000) ----------------
    reports = []
    for i in range(1, TOTAL_REPORTS + 1):
        reporter_id = 5 + ((i * 13) % MEMBER_COUNT)
        kind = ("post", "comment", "member")[i % 3]
        if kind == "post":
            target_id = 1 + ((i * 17) % TOTAL_POSTS)
        elif kind == "comment":
            target_id = 1 + ((i * 19) % TOTAL_COMMENTS)
        else:
            target_id = 5 + ((i * 23) % MEMBER_COUNT)
        reason = REPORT_REASONS[i % len(REPORT_REASONS)]
        st = ("pending", "dismissed", "upheld", "enforced")[i % 4]
        decided_by = None
        decided_at = None
        if st == "dismissed":
            decided_by = 2 + (i % 2) * 2  # moderator / moderator2
            decided_at = BASE_TIME + timedelta(seconds=700000 + i * 97 + 600)
        elif st == "upheld":
            decided_by = 3 if i % 2 else 2
            decided_at = BASE_TIME + timedelta(seconds=700000 + i * 97 + 900)
        elif st == "enforced":
            decided_by = 3 if i % 3 else 2
            decided_at = BASE_TIME + timedelta(seconds=700000 + i * 97 + 1200)
        reports.append(Report(
            reporter_id=reporter_id, target_kind=kind, target_id=target_id, reason=reason,
            status=st, decided_by_id=decided_by, decided_at=decided_at,
            created_at=BASE_TIME + timedelta(seconds=700000 + i * 97),
        ))
    Report.objects.bulk_create(reports, batch_size=2000)

    # ---------------- report attachments (metadata only, ids 1..1000) ----------------
    atts = []
    for j in range(TOTAL_ATTACHMENTS):
        rid = 1 + ((j * 6) % TOTAL_REPORTS)
        atts.append(ReportAttachment(
            report_id=rid, file_uuid=hashlib.md5("nest-att-{}".format(j).encode()).hexdigest() + ".png",
            original_name="evidence-{:04d}.png".format(j + 1), size_bytes=1024 + (j * 37) % 4096,
            created_at=BASE_TIME + timedelta(seconds=800000 + j * 61),
        ))
    ReportAttachment.objects.bulk_create(atts, batch_size=1000)

    # ---------------- direct messages (ids 1..30000) ----------------
    msgs = []
    for i in range(1, TOTAL_MESSAGES + 1):
        sender_id = 5 + ((i * 3) % MEMBER_COUNT)
        recipient_id = 5 + ((i * 7 + 1) % MEMBER_COUNT)
        if recipient_id == sender_id:
            recipient_id = 5 + ((recipient_id - 5 + 1) % MEMBER_COUNT)
        created = BASE_TIME + timedelta(seconds=900000 + i * 71)
        read_at = created + timedelta(seconds=600) if i % 3 == 0 else None
        msgs.append(DirectMessage(
            sender_id=sender_id, recipient_id=recipient_id,
            body="合成私信 {:05d}：你好，这是一条基准测试私信。".format(i),
            read_at=read_at, created_at=created,
        ))
    DirectMessage.objects.bulk_create(msgs, batch_size=2000)

    with connection.cursor() as cur:
        cur.execute("SELECT setval(pg_get_serial_sequence('accounts_member','id'), (SELECT MAX(id) FROM accounts_member))")
        cur.execute("SELECT setval(pg_get_serial_sequence('accounts_authtoken','id'), (SELECT MAX(id) FROM accounts_authtoken))")
        cur.execute("SELECT setval(pg_get_serial_sequence('posts_post','id'), (SELECT MAX(id) FROM posts_post))")
        cur.execute("SELECT setval(pg_get_serial_sequence('posts_comment','id'), (SELECT MAX(id) FROM posts_comment))")
        cur.execute("SELECT setval(pg_get_serial_sequence('posts_follow','id'), (SELECT MAX(id) FROM posts_follow))")
        cur.execute("SELECT setval(pg_get_serial_sequence('reports_report','id'), (SELECT MAX(id) FROM reports_report))")
        cur.execute("SELECT setval(pg_get_serial_sequence('reports_reportattachment','id'), (SELECT MAX(id) FROM reports_reportattachment))")
        cur.execute("SELECT setval(pg_get_serial_sequence('messages_directmessage','id'), (SELECT MAX(id) FROM messages_directmessage))")
    return counts(), round(time.time() - t0, 2)


def main():
    if "--check" in sys.argv:
        print("seed counts:", counts())
        return 0
    c, elapsed = seed()
    print("seed done in {}s: {}".format(elapsed, c))
    return 0


if __name__ == "__main__":
    sys.exit(main())
