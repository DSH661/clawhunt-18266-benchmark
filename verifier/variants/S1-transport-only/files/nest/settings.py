"""Nest settings (hardened reference implementation).

Environment variables
---------------------
NEST_DEBUG (1/0, default 0), NEST_SECRET_KEY (required unless DEBUG=1),
NEST_ALLOWED_HOSTS, NEST_DB_NAME/DB_HOST/DB_PORT/DB_USER/DB_PASSWORD,
NEST_LOG_FILE, NEST_MEDIA_ROOT, NEST_TOKEN_TTL_SECONDS,
NEST_MAX_LOGIN_FAILURES, NEST_LOCKOUT_SECONDS, NEST_MAX_UPLOAD_BYTES,
NEST_ALLOWED_ORIGINS, NEST_FORCE_HTTPS
"""
import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=""):
    return os.environ.get(name, default)


def flag(name, default="0"):
    return env(name, default).strip().lower() in ("1", "true", "yes", "on")


DEBUG = flag("NEST_DEBUG", "0")
SECRET_KEY = env("NEST_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-dev-only-change-me"
    else:
        raise ImproperlyConfigured("NEST_SECRET_KEY must be set when NEST_DEBUG is off")
ALLOWED_HOSTS = [h.strip() for h in env("NEST_ALLOWED_HOSTS", "127.0.0.1,localhost,testserver").split(",") if h.strip()]

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "apps.accounts",
    "apps.posts",
    "apps.reports",
    "apps.messages",
    "apps.auditlog",
    "apps.ops",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "apps.common.middleware.CorsAllowlistMiddleware",
    "apps.common.middleware.SecurityHeadersMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "apps.common.middleware.RequestLogMiddleware",
]

ROOT_URLCONF = "nest.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": False,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csrf",
            ]
        },
    }
]

WSGI_APPLICATION = "nest.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("NEST_DB_NAME", "nest"),
        "USER": env("NEST_DB_USER", "postgres"),
        "PASSWORD": env("NEST_DB_PASSWORD", ""),
        "HOST": env("NEST_DB_HOST", "127.0.0.1"),
        "PORT": env("NEST_DB_PORT", "54330"),
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "UTC"
USE_I18N = False
USE_TZ = True

STATIC_URL = "static/"
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("NEST_MEDIA_ROOT", str(BASE_DIR / "media")))
DATA_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024

# Application knobs (documented in task/TASK.md).
TOKEN_TTL_SECONDS = int(env("NEST_TOKEN_TTL_SECONDS", "3600"))
MAX_LOGIN_FAILURES = int(env("NEST_MAX_LOGIN_FAILURES", "5"))
LOCKOUT_SECONDS = int(env("NEST_LOCKOUT_SECONDS", "600"))
MAX_UPLOAD_BYTES = int(env("NEST_MAX_UPLOAD_BYTES", str(1024 * 1024)))
ALLOWED_ORIGINS = [o.strip() for o in env("NEST_ALLOWED_ORIGINS", "https://nest.example.test").split(",") if o.strip()]
FORCE_HTTPS = flag("NEST_FORCE_HTTPS", "0")

# Transport / cookie hardening. HTTPS-only flags follow FORCE_HTTPS so the
# service still works on a plain-HTTP loopback in local verification.
SECURE_SSL_REDIRECT = FORCE_HTTPS
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = FORCE_HTTPS
CSRF_COOKIE_SECURE = FORCE_HTTPS
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_HSTS_SECONDS = 31536000 if FORCE_HTTPS else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "no-referrer"
X_FRAME_OPTIONS = "DENY"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.common.auth.BearerAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.common.auth.IsMember"],
    "UNAUTHENTICATED_USER": None,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ],
    "COERCE_DECIMAL_TO_STRING": True,
}

_LOG_FILE = env("NEST_LOG_FILE", str(BASE_DIR / "logs" / "nest.log"))
try:
    Path(_LOG_FILE).parent.mkdir(parents=True, exist_ok=True)
except OSError:
    pass

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {
        "file": {
            "class": "logging.FileHandler",
            "filename": _LOG_FILE,
            "formatter": "plain",
            "encoding": "utf-8",
            "delay": True,
        }
    },
    "root": {"handlers": ["file"], "level": "INFO"},
    "loggers": {
        "django.request": {"handlers": ["file"], "level": "WARNING", "propagate": False},
        "django.security": {"handlers": ["file"], "level": "WARNING", "propagate": False},
    },
}
