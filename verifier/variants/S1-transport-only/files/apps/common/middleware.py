"""Custom middleware (hardened reference): CORS allowlist, security headers, request log."""
import logging
import time

from django.conf import settings
from django.http import HttpResponse

logger = logging.getLogger("apps.common.middleware")


class CorsAllowlistMiddleware:
    """Only echo CORS headers for origins listed in NEST_ALLOWED_ORIGINS."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        origin = request.headers.get("Origin", "")
        allowed = bool(origin) and origin in settings.ALLOWED_ORIGINS
        if request.method == "OPTIONS" and origin and request.headers.get("Access-Control-Request-Method"):
            resp = HttpResponse(status=204)
            if allowed:
                resp["Access-Control-Allow-Origin"] = origin
                resp["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
                resp["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
                resp["Access-Control-Max-Age"] = "600"
                resp["Vary"] = "Origin"
            return resp
        response = self.get_response(request)
        if allowed:
            response["Access-Control-Allow-Origin"] = origin
            response["Vary"] = "Origin"
        return response


class SecurityHeadersMiddleware:
    """Baseline browser hardening headers for every response."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["X-Content-Type-Options"] = "nosniff"
        response["X-Frame-Options"] = "DENY"
        response["Referrer-Policy"] = "no-referrer"
        response["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'; base-uri 'self'"
        response["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        return response


class RequestLogMiddleware:
    """Structured one-line access log (never logs query strings, bodies or credentials)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        started = time.monotonic()
        response = self.get_response(request)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        logger.info(
            "request method=%s path=%s status=%s elapsed_ms=%s",
            request.method, request.path, getattr(response, "status_code", 0), elapsed_ms,
        )
        return response


class CorsWildcardMiddleware:
    """Placeholder kept for symmetry; not enabled in the hardened settings."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)
