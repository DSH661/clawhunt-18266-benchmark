"""Alternative authorization helpers (table-driven role sets)."""

_STAFF = frozenset(("moderator", "safety", "admin"))


def _role(actor):
    return getattr(actor, "role", None)


def is_admin(actor) -> bool:
    return _role(actor) == "admin"


def is_moderator(actor) -> bool:
    return _role(actor) in _STAFF


def is_safety(actor) -> bool:
    return _role(actor) in ("safety", "admin")


def can_read_post(actor, post) -> bool:
    if actor is None:
        return False
    return actor.id == post.author_id or _role(actor) in _STAFF or (post.status == "published" and post.visibility == "public")


def can_edit_post(actor, post) -> bool:
    return actor is not None and actor.id == post.author_id


def can_read_report(actor, report) -> bool:
    return actor is not None and (report.reporter_id == actor.id or _role(actor) in _STAFF)


def can_decide_report(actor, report) -> bool:
    return actor is not None and _role(actor) in _STAFF and report.reporter_id != actor.id


def can_read_message(actor, message) -> bool:
    return actor is not None and actor.id in (message.sender_id, message.recipient_id)
