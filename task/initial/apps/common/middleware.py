"""Custom middleware (initial workspace: wildcard CORS, no security headers)."""


class CorsWildcardMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response["Access-Control-Allow-Origin"] = "*"
        response["Access-Control-Allow-Headers"] = "*"
        response["Access-Control-Allow-Methods"] = "*"
        return response


class SecurityHeadersMiddleware:
    """Placeholder kept for symmetry; not enabled in the initial settings."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)


class CorsAllowlistMiddleware:
    """Placeholder kept for symmetry; not enabled in the initial settings."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)


class RequestLogMiddleware:
    """Placeholder kept for symmetry; not enabled in the initial settings."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)
