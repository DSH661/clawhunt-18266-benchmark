from django.db import models
from django.utils import timezone


class Post(models.Model):
    author = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="posts", db_column="author_id")
    title = models.CharField(max_length=200)
    body = models.TextField()
    visibility = models.CharField(max_length=16, default="public")  # public|friends|private
    status = models.CharField(max_length=16, default="published")  # published|draft|hidden
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "posts_post"
        indexes = [
            models.Index(fields=["status", "visibility", "-created_at", "-id"], name="ix_posts_public_feed"),
            models.Index(fields=["author", "-created_at"], name="ix_posts_author_created"),
        ]


class Comment(models.Model):
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments", db_column="post_id")
    author = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="comments", db_column="author_id")
    body = models.CharField(max_length=1000)
    status = models.CharField(max_length=16, default="visible")  # visible|hidden
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "posts_comment"
        indexes = [
            models.Index(fields=["post", "status", "created_at"], name="ix_comments_post_status"),
        ]


class Follow(models.Model):
    follower = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="following", db_column="follower_id")
    followee = models.ForeignKey("accounts.Member", on_delete=models.CASCADE, related_name="followers", db_column="followee_id")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "posts_follow"
        unique_together = (("follower", "followee"),)
        indexes = [
            models.Index(fields=["follower", "-created_at"], name="ix_follows_follower_created"),
        ]
