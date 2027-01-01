"""Shared API helpers."""
import json

from django.http import JsonResponse


def json_body(request):
    """Parse a JSON request body into a dict (empty dict on malformed input)."""
    if not request.body:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def error_response(detail, status):
    return JsonResponse({"detail": detail}, status=status)
