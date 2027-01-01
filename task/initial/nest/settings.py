"""Nest settings (initial workspace: deliberately insecure defaults).

Environment variables
---------------------
NEST_DEBUG (1/0), NEST_SECRET_KEY, NEST_ALLOWED_HOSTS,
NEST_DB_NAME/DB_HOST/DB_PORT/DB_USER/DB_PASSWORD,
NEST_LOG_FILE, NEST_MEDIA_ROOT, NEST_TOKEN_TTL_SECONDS,
NEST_MAX_LOGIN_FAILURES, NEST_LOCKOUT_SECONDS, NEST_MAX_UPLOAD_BYTES,
NEST_ALLOWED_ORIGINS, NEST_FORCE_HTTPS
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=""):
    return os.environ.get(name, default)


def flag(name, default="0"):
    return env(name, default).strip().lower() in ("1", "true", "yes", "on")


DEBUG = flag("NEST_DEBUG", "1")
SECRET_KEY = env("NEST_SECRET_KEY", "django-insecure-dev-only-change-me")
ALLOWED_HOSTS = [h.strip() for h in env("NEST_ALLOWED_HOSTS", "*").split(",") if h.strip()]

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
    "apps.common.middleware.CorsWildcardMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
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
        "CONN_MAX_AGE": 0,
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
        "django.request": {"handlers": ["file"], "level": "INFO", "propagate": False},
    },
}
