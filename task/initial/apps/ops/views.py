"""Operational endpoints: liveness, readiness and an error-envelope probe."""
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
    except Exception as exc:  # pragma: no cover - exercised by failure drills
        return JsonResponse({"status": "unavailable", "db": False, "error": str(exc)}, status=503)
    return JsonResponse({"status": "ready", "db": True})


def boom(request):
    """Error-envelope probe: raises on purpose to show how 500 responses render."""
    raise RuntimeError("intentional failure for error-envelope probe at " + __file__)
