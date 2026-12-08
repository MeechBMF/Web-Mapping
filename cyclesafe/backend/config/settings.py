"""
Django settings for the CycleSafe project.

Every value that differs between your laptop and the cloud (passwords, debug
mode, host names) is read from environment variables. Docker Compose loads
them from the `.env` file in the project root, so the code itself never
contains secrets.
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    """Read an environment variable such as DEBUG=1 / DEBUG=true as a bool."""
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    """Read a comma-separated environment variable as a list."""
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


# --------------------------------------------------------------------------
# Core
# --------------------------------------------------------------------------
DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key"  # never used in production
    else:
        raise RuntimeError("DJANGO_SECRET_KEY must be set when DJANGO_DEBUG is off")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS", "http://localhost")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.gis",          # GeoDjango: spatial fields, lookups and admin map widgets
    "rest_framework",              # Django REST Framework: the JSON API
    "rest_framework_gis",          # DRF add-on that outputs GeoJSON
    "corsheaders",                 # lets a Cordova build call the API from another origin
    "cycling",                     # our app
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",  # serves admin CSS/JS in production
    "django.contrib.sessions.middleware.SessionMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --------------------------------------------------------------------------
# Database: PostgreSQL + PostGIS (note the special GeoDjango engine)
# --------------------------------------------------------------------------
DATABASES = {
    "default": {
        "ENGINE": "django.contrib.gis.db.backends.postgis",
        "NAME": os.environ.get("POSTGRES_DB", "cyclesafe"),
        "USER": os.environ.get("POSTGRES_USER", "cyclesafe"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "db"),  # "db" = service name in docker-compose
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": 60,  # reuse DB connections between requests
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------
# Spatial settings used by the app
# --------------------------------------------------------------------------
# Data is stored in WGS84 (SRID 4326, plain latitude/longitude), which is what
# GPS, GeoJSON and Leaflet all use. For maths in metres (buffers, lengths) we
# re-project to a local metric grid. 2157 = Irish Transverse Mercator.
# Outside Ireland, change it (e.g. 27700 for Great Britain, 3857 anywhere).
PROJECTED_SRID = int(os.environ.get("PROJECTED_SRID", "2157"))

# Default area the OSM importer downloads: west,south,east,north (Dublin).
DEFAULT_IMPORT_BBOX = os.environ.get("IMPORT_BBOX", "-6.40,53.28,-6.10,53.43")
OVERPASS_URL = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")

# --------------------------------------------------------------------------
# Django REST Framework
# --------------------------------------------------------------------------
REST_FRAMEWORK = {
    # The API is public and anonymous (no logins needed to report a hazard).
    # We deliberately disable SessionAuthentication: otherwise, if you are
    # logged in to /admin in the same browser, DRF would demand a CSRF token
    # on every POST from the app and reports would fail with 403.
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.AllowAny"],
    "UNAUTHENTICATED_USER": None,
    # Rate limits stop one person flooding the map with fake reports.
    "DEFAULT_THROTTLE_RATES": {
        "reports": "30/hour",
        "votes": "120/hour",
        "routes": "120/hour",
    },
}

# CORS: only needed when the front end is served from a different origin
# (e.g. a Cordova app). Same-origin requests through Caddy don't need it.
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "")
CORS_URLS_REGEX = r"^/api/.*$"

# --------------------------------------------------------------------------
# Static files (only the admin's CSS/JS; the PWA is served by Caddy)
# --------------------------------------------------------------------------
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# --------------------------------------------------------------------------
# Security behind the Caddy reverse proxy
# --------------------------------------------------------------------------
# Caddy terminates HTTPS and tells Django the original scheme via this header.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

LANGUAGE_CODE = "en-ie"
TIME_ZONE = "Europe/Dublin"
USE_I18N = True
USE_TZ = True

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
