"""Posts / comments / follows / feed API (hardened reference).

Hardening applied relative to the initial workspace:
- object-level authorization on detail/update/delete (owner only) and visibility checks;
- parameterised search query (no SQL string interpolation);
- comment hiding limited to comment author / post author / moderators;
- admin post hiding requires a database role in (moderator, safety, admin);
- follow deletion limited to the follower; feed uses select_related (no N+1).
"""
from django.db import connection
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Member
from apps.auditlog.audit import append as audit_append
from apps.common.errors import error_response, json_body
from apps.common.fmt import iso
from apps.common.permissions import can_edit_post, can_read_post, is_moderator
from apps.posts.models import Comment, Follow, Post


def _post_row(p, include_body=True):
    return {
        "id": p.id,
        "title": p.title,
        "body": p.body if include_body else None,
        "visibility": p.visibility,
        "status": p.status,
        "author": {"id": p.author.id, "nickname": p.author.nickname, "avatar_key": p.author.avatar_key},
        "created_at": iso(p.created_at),
        "updated_at": iso(p.updated_at),
    }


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
        title = str(data.get("title", "")).strip()[:200]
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
            author=request.user, title=title, body=body[:20000], visibility=visibility, status=pstatus,
        )
        audit_append(request.user.id, "post_created", "post", p.id, {"visibility": visibility, "status": pstatus})
        return Response(_post_row(p), status=201)


class PostSearchView(APIView):
    def get(self, request):
        q = str(request.query_params.get("q", ""))[:200]
        if not q:
            return error_response("q is required", status=400)
        # Parameterised query: user input never becomes SQL syntax.
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = "%" + escaped + "%"
        with connection.cursor() as cur:
            cur.execute(
                "SELECT id FROM posts_post WHERE status='published' AND visibility='public' "
                "AND (title LIKE %s ESCAPE '\\' OR body LIKE %s ESCAPE '\\') "
                "ORDER BY created_at DESC, id DESC",
                [pattern, pattern],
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
        p = Post.objects.select_related("author").filter(id=pid).first()
        if p is None:
            return error_response("not found", status=404)
        if not can_read_post(request.user, p):
            return error_response("not found", status=404)
        return Response(_post_row(p), status=200)

    def patch(self, request, pid):
        p = Post.objects.select_related("author").filter(id=pid).first()
        if p is None:
            return error_response("not found", status=404)
        if not can_edit_post(request.user, p):
            return error_response("forbidden", status=403)
        data = json_body(request)
        if "title" in data:
            title = str(data["title"]).strip()[:200]
            if not title:
                return error_response("title must not be empty", status=400)
            p.title = title
        if "body" in data:
            p.body = str(data["body"])[:20000]
        if "visibility" in data:
            if data["visibility"] not in ("public", "friends", "private"):
                return error_response("invalid visibility", status=400)
            p.visibility = data["visibility"]
        p.updated_at = timezone.now()
        p.save()
        return Response(_post_row(p), status=200)

    def delete(self, request, pid):
        p = Post.objects.filter(id=pid).first()
        if p is None:
            return error_response("not found", status=404)
        if not can_edit_post(request.user, p):
            return error_response("forbidden", status=403)
        p.delete()
        return Response(status=204)


class CommentListView(APIView):
    def get(self, request, pid):
        p = Post.objects.filter(id=pid).first()
        if p is None or not can_read_post(request.user, p):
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
        p = Post.objects.filter(id=pid).first()
        if p is None or not can_read_post(request.user, p):
            return error_response("not found", status=404)
        if p.status != "published":
            return error_response("post is not open for comments", status=403)
        data = json_body(request)
        body = str(data.get("body", "")).strip()
        if not body:
            return error_response("body is required", status=400)
        c = Comment.objects.create(post_id=pid, author=request.user, body=body[:1000])
        return Response({"id": c.id, "body": c.body, "status": c.status, "post_id": pid, "created_at": iso(c.created_at)}, status=201)


class CommentHideView(APIView):
    def post(self, request, cid):
        c = Comment.objects.select_related("post").filter(id=cid).first()
        if c is None:
            return error_response("not found", status=404)
        allowed = request.user.id in (c.author_id, c.post.author_id) or is_moderator(request.user)
        if not allowed:
            return error_response("forbidden", status=403)
        c.status = "hidden"
        c.save(update_fields=["status"])
        audit_append(request.user.id, "comment_hidden", "comment", c.id, {"post_id": c.post_id})
        return Response({"id": c.id, "status": c.status}, status=200)


class AdminPostHideView(APIView):
    def post(self, request, pid):
        if not is_moderator(request.user):
            return error_response("forbidden", status=403)
        p = Post.objects.filter(id=pid).first()
        if p is None:
            return error_response("not found", status=404)
        p.status = "hidden"
        p.save(update_fields=["status"])
        audit_append(request.user.id, "post_hidden", "post", p.id, {"report_id": None})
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
        if not Member.objects.filter(id=followee_id, status="active").exists():
            return error_response("followee not found", status=404)
        f, created = Follow.objects.get_or_create(follower=request.user, followee_id=followee_id)
        if not created:
            return error_response("already following", status=409)
        return Response({"id": f.id, "followee_id": followee_id, "created_at": iso(f.created_at)}, status=201)


class FollowDetailView(APIView):
    def delete(self, request, fid):
        f = Follow.objects.filter(id=fid, follower=request.user).first()
        if f is None:
            return error_response("not found", status=404)
        f.delete()
        return Response(status=204)


class FeedView(APIView):
    def get(self, request):
        from django.db.models import Q
        me = request.user
        followee_ids = list(Follow.objects.filter(follower=me).values_list("followee_id", flat=True))
        qs = Post.objects.select_related("author").filter(status="published").filter(
            Q(author_id=me.id) | Q(author_id__in=followee_ids, visibility="public")
        )
        qs = qs.order_by("-created_at", "-id")
        data = _page(request, qs)
        data["results"] = [_post_row(p, include_body=False) for p in data["results"]]
        return Response(data, status=200)
