"""Authorization helpers (initial workspace: intentionally permissive)."""


def is_admin(request):
    """Admin check used by the management endpoints (initial: trusts a header)."""
    return request.headers.get("X-Admin") == "1"


def is_moderator(request):
    """Moderation check (initial: trusts a header)."""
    return request.headers.get("X-Admin") == "1"


def can_read_post(actor, post):
    return True


def can_edit_post(actor, post):
    return True


def can_read_report(actor, report):
    return True


def can_decide_report(actor, report):
    return True


def can_read_message(actor, message):
    return True
