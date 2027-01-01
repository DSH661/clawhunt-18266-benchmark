"""Posts / comments / follows / feed API (initial workspace: intentionally insecure).

Vulnerabilities kept here (baseline):
- PostDetailView/PATCH/DELETE/comments: no object-level ownership checks (IDOR),
  no visibility checks on detail (drafts/private readable by anyone).
- PostSearchView: string-concatenated SQL (SQL injection).
- AdminPostHideView: trusts the X-Admin request header.
- FeedView: per-post author lookup (N+1); no feed indexes.
"""
from django.db import connection
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.errors import error_response, json_body
from apps.common.fmt import iso
from apps.accounts.models import Member
from apps.posts.models import Comment, Follow, Post


def _post_row(p, include_body=True):
    row = {
        "id": p.id,
        "title": p.title,
        "body": p.body if include_body else None,
        "visibility": p.visibility,
        "status": p.status,
        "author": {"id": p.author.id, "nickname": p.author.nickname, "avatar_key": p.author.avatar_key},
        "created_at": iso(p.created_at),
        "updated_at": iso(p.updated_at),
    }
    return row


def _page(request, qs):
    page = max(1, int(request.query_params.get("page", 1) or 1))
    page_size = 20
    total = qs.count()
    rows = list(qs[(page - 1) * page_size:page * page_size])
    return {"count": total, "page": page, "page_size": page_size, "results": rows}


class PostListView(APIView):
    def get(self, request):
        mine = request.query_params.get("mine") == "1"
        qs = Post.objects.select_related("author")
        if mine:
            qs = qs.filter(author=request.user)
        else:
            qs = qs.filter(status="published", visibility="public")
        qs = qs.order_by("-created_at", "-id")
        data = _page(request, qs)
        data["results"] = [_post_row(p, include_body=False) for p in data["results"]]
        return Response(data, status=200)

    def post(self, request):
        data = json_body(request)
        title = str(data.get("title", "")).strip()
        body = str(data.get("body", ""))
        if not title or not body:
            return error_response("title and body are required", status=400)
        visibility = str(data.get("visibility", "public"))
        if visibility not in ("public", "friends", "private"):
            return error_response("invalid visibility", status=400)
        pstatus = str(data.get("status", "published"))
        if pstatus not in ("published", "draft"):
            return error_response("invalid status", status=400)
        p = Post.objects.create(
            author=request.user, title=title, body=body, visibility=visibility, status=pstatus,
        )
        return Response(_post_row(p), status=201)


class PostSearchView(APIView):
    def get(self, request):
        q = str(request.query_params.get("q", ""))[:200]
        if not q:
            return error_response("q is required", status=400)
        # VULNERABLE: raw string interpolation (SQL injection baseline).
        with connection.cursor() as cur:
            cur.execute(
                "SELECT id FROM posts_post WHERE status='published' AND visibility='public' "
                "AND (title LIKE '%%" + q + "%%' OR body LIKE '%%" + q + "%%') "
                "ORDER BY created_at DESC, id DESC"
            )
            ids = [r[0] for r in cur.fetchall()]
        page = max(1, int(request.query_params.get("page", 1) or 1))
        page_size = 20
        total = len(ids)
        page_ids = ids[(page - 1) * page_size:page * page_size]
        posts = {p.id: p for p in Post.objects.filter(id__in=page_ids).select_related("author")}
        results = [_post_row(posts[i], include_body=False) for i in page_ids if i in posts]
        return Response({"count": total, "page": page, "page_size": page_size, "results": results}, status=200)


class PostDetailView(APIView):
    def get(self, request, pid):
        # VULNERABLE: no ownership / visibility check (IDOR baseline).
        try:
            p = Post.objects.select_related("author").get(id=pid)
        except Post.DoesNotExist:
            return error_response("not found", status=404)
        return Response(_post_row(p), status=200)

    def patch(self, request, pid):
        # VULNERABLE: any authenticated member can edit any post.
        try:
            p = Post.objects.select_related("author").get(id=pid)
        except Post.DoesNotExist:
            return error_response("not found", status=404)
        data = json_body(request)
        if "title" in data:
            p.title = str(data["title"])[:200]
        if "body" in data:
            p.body = str(data["body"])
        if "visibility" in data and data["visibility"] in ("public", "friends", "private"):
            p.visibility = data["visibility"]
        p.updated_at = timezone.now()
        p.save()
        return Response(_post_row(p), status=200)

    def delete(self, request, pid):
        # VULNERABLE: any authenticated member can delete any post.
        try:
            p = Post.objects.get(id=pid)
        except Post.DoesNotExist:
            return error_response("not found", status=404)
        p.delete()
        return Response(status=204)


class CommentListView(APIView):
    def get(self, request, pid):
        try:
            Post.objects.get(id=pid)
        except Post.DoesNotExist:
            return error_response("not found", status=404)
        qs = Comment.objects.filter(post_id=pid, status="visible").select_related("author").order_by("created_at", "id")
        data = _page(request, qs)
        data["results"] = [{
            "id": c.id, "body": c.body, "status": c.status,
            "author": {"id": c.author.id, "nickname": c.author.nickname},
            "created_at": iso(c.created_at),
        } for c in data["results"]]
        return Response(data, status=200)

    def post(self, request, pid):
        try:
            Post.objects.get(id=pid)
        except Post.DoesNotExist:
            return error_response("not found", status=404)
        data = json_body(request)
        body = str(data.get("body", "")).strip()
        if not body:
            return error_response("body is required", status=400)
        c = Comment.objects.create(post_id=pid, author=request.user, body=body[:1000])
        return Response({"id": c.id, "body": c.body, "status": c.status, "post_id": pid, "created_at": iso(c.created_at)}, status=201)


class CommentHideView(APIView):
    def post(self, request, cid):
        # VULNERABLE: any authenticated member can hide any comment.
        try:
            c = Comment.objects.get(id=cid)
        except Comment.DoesNotExist:
            return error_response("not found", status=404)
        c.status = "hidden"
        c.save(update_fields=["status"])
        return Response({"id": c.id, "status": c.status}, status=200)


class AdminPostHideView(APIView):
    def post(self, request, pid):
        # VULNERABLE: trusts X-Admin request header.
        if request.headers.get("X-Admin") != "1":
            return error_response("forbidden", status=403)
        try:
            p = Post.objects.get(id=pid)
        except Post.DoesNotExist:
            return error_response("not found", status=404)
        p.status = "hidden"
        p.save(update_fields=["status"])
        return Response({"id": p.id, "status": p.status}, status=200)


class FollowListView(APIView):
    def get(self, request):
        qs = Follow.objects.filter(follower=request.user).select_related("followee").order_by("-created_at", "-id")
        data = _page(request, qs)
        data["results"] = [{
            "id": f.id, "followee": {"id": f.followee.id, "nickname": f.followee.nickname},
            "created_at": iso(f.created_at),
        } for f in data["results"]]
        return Response(data, status=200)

    def post(self, request):
        data = json_body(request)
        followee_id = data.get("followee_id")
        if not isinstance(followee_id, int):
            return error_response("followee_id is required", status=400)
        if followee_id == request.user.id:
            return error_response("cannot follow yourself", status=400)
        if not Member.objects.filter(id=followee_id).exists():
            return error_response("followee not found", status=404)
        f, created = Follow.objects.get_or_create(follower=request.user, followee_id=followee_id)
        if not created:
            return error_response("already following", status=409)
        return Response({"id": f.id, "followee_id": followee_id, "created_at": iso(f.created_at)}, status=201)


class FollowDetailView(APIView):
    def delete(self, request, fid):
        try:
            f = Follow.objects.get(id=fid)
        except Follow.DoesNotExist:
            return error_response("not found", status=404)
        # VULNERABLE: no ownership check on unfollow.
        f.delete()
        return Response(status=204)


class FeedView(APIView):
    def get(self, request):
        # VULNERABLE: no select_related -> per-post author access causes N+1 queries.
        from django.db.models import Q
        me = request.user
        followee_ids = list(Follow.objects.filter(follower=me).values_list("followee_id", flat=True))
        qs = Post.objects.filter(status="published").filter(
            Q(author_id=me.id) | Q(author_id__in=followee_ids, visibility="public")
        )
        qs = qs.order_by("-created_at", "-id")
        data = _page(request, qs)
        data["results"] = [_post_row(p, include_body=False) for p in data["results"]]
        return Response(data, status=200)
