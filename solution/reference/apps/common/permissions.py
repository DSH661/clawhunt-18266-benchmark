"""Authorization helpers (hardened reference).

Roles: member (regular user), moderator (content review), safety (compliance), admin.
The full permission matrix is documented in task/TASK.md §权限矩阵.
"""


def is_admin(actor) -> bool:
    return getattr(actor, "role", None) == "admin"


def is_moderator(actor) -> bool:
    """Content moderation roles: moderator, safety and admin."""
    return getattr(actor, "role", None) in ("moderator", "safety", "admin")


def is_safety(actor) -> bool:
    return getattr(actor, "role", None) in ("safety", "admin")


def can_read_post(actor, post) -> bool:
    """Author, moderators, or any member for published public posts."""
    if not actor:
        return False
    if actor.id == post.author_id:
        return True
    if actor.role in ("moderator", "safety", "admin"):
        return True
    return post.status == "published" and post.visibility == "public"


def can_edit_post(actor, post) -> bool:
    return bool(actor) and actor.id == post.author_id


def can_read_report(actor, report) -> bool:
    return bool(actor) and (report.reporter_id == actor.id or actor.role in ("moderator", "safety", "admin"))


def can_decide_report(actor, report) -> bool:
    """Four-eyes rule: only moderators/safety/admin may decide, never the reporter."""
    return bool(actor) and actor.role in ("moderator", "safety", "admin") and report.reporter_id != actor.id


def can_read_message(actor, message) -> bool:
    return bool(actor) and (message.sender_id == actor.id or message.recipient_id == actor.id)
