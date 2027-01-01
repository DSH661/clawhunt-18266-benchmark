"""Operational endpoints: liveness, readiness, error-envelope probe and 500 handler."""
import logging

from django.db import connection
from django.http import JsonResponse

logger = logging.getLogger("apps.ops")


def healthz(request):
    return JsonResponse({"status": "ok"})


def readyz(request):
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
            cur.fetchone()
    except Exception:  # pragma: no cover - exercised by failure drills
        logger.error("readyz db check failed")
        return JsonResponse({"status": "unavailable", "db": False}, status=503)
    return JsonResponse({"status": "ready", "db": True})


def boom(request):
    """Error-envelope probe: raises on purpose; production must answer with a generic JSON 500."""
    raise RuntimeError("intentional failure for error-envelope probe at " + __file__)


def server_error(request):
    """Generic 500 envelope: never expose tracebacks, file paths, settings or secrets."""
    return JsonResponse({"detail": "internal error"}, status=500)
