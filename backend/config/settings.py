"""Environment driven settings; SQLite is for local development only."""
import os
from pathlib import Path
from datetime import timedelta
from urllib.parse import parse_qs, unquote, urlparse
from dotenv import load_dotenv
BASE_DIR = Path(__file__).resolve().parent.parent
# Explicit process environment variables take precedence over local development values.
load_dotenv(BASE_DIR / ".env", override=False)
DEBUG = os.getenv("NOTIFYHUB_DEBUG", os.getenv("DEBUG", "false")).lower() == "true"
if os.getenv("NOTIFYHUB_ENV", "development").lower() == "production" and DEBUG:
    raise RuntimeError("DEBUG must be disabled in production")
SECRET_KEY = os.getenv("SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "local-development-only-change-me"
    else:
        raise RuntimeError("SECRET_KEY must be configured when DEBUG is false")
ALLOWED_HOSTS = [x.strip() for x in os.getenv("ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "").split(",") if x.strip()]
render_hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
if render_hostname and render_hostname not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(render_hostname)
if not DEBUG and (not ALLOWED_HOSTS or "*" in ALLOWED_HOSTS):
    raise RuntimeError("Explicit ALLOWED_HOSTS without a wildcard are required in production")
INSTALLED_APPS = ["django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes", "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles", "rest_framework", "corsheaders", "drf_spectacular", "rest_framework_simplejwt.token_blacklist", "notifications"]
MIDDLEWARE = ["django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware", "corsheaders.middleware.CorsMiddleware", "django.contrib.sessions.middleware.SessionMiddleware", "django.middleware.common.CommonMiddleware", "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware", "django.contrib.messages.middleware.MessageMiddleware", "django.middleware.clickjacking.XFrameOptionsMiddleware"]
ROOT_URLCONF = "config.urls"
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [], "APP_DIRS": True, "OPTIONS": {"context_processors": ["django.template.context_processors.debug", "django.template.context_processors.request", "django.contrib.auth.context_processors.auth", "django.contrib.messages.context_processors.messages"]}}]
WSGI_APPLICATION = "config.wsgi.application"
DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
if DATABASE_URL:
    parsed_database_url = urlparse(DATABASE_URL)
    if parsed_database_url.scheme not in {"postgres", "postgresql"} or not parsed_database_url.hostname or not parsed_database_url.path.strip("/"):
        raise RuntimeError("DATABASE_URL must be a valid PostgreSQL connection URL")
    database_options = {}
    ssl_mode = parse_qs(parsed_database_url.query).get("sslmode", [None])[0]
    if not DEBUG:
        if ssl_mode and ssl_mode not in {"require", "verify-ca", "verify-full"}:
            raise RuntimeError("Production DATABASE_URL must use encrypted PostgreSQL connections")
        database_options["sslmode"] = ssl_mode or "require"
    elif ssl_mode:
        database_options["sslmode"] = ssl_mode
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": unquote(parsed_database_url.path.lstrip("/")), "USER": unquote(parsed_database_url.username or ""), "PASSWORD": unquote(parsed_database_url.password or ""), "HOST": parsed_database_url.hostname, "PORT": str(parsed_database_url.port or 5432), "CONN_MAX_AGE": 60, "CONN_HEALTH_CHECKS": True, "OPTIONS": database_options}}
elif os.getenv("DB_NAME"):
    if not DEBUG:
        raise RuntimeError("Use DATABASE_URL for PostgreSQL outside DEBUG")
    DATABASES = {"default": {"ENGINE": "django.db.backends.postgresql", "NAME": os.environ["DB_NAME"], "USER": os.environ["DB_USER"], "PASSWORD": os.environ["DB_PASSWORD"], "HOST": os.environ["DB_HOST"], "PORT": os.getenv("DB_PORT", "5432"), "CONN_MAX_AGE": 60}}
else:
    if not DEBUG:
        raise RuntimeError("DATABASE_URL is required outside DEBUG")
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}
AUTH_PASSWORD_VALIDATORS = [{"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"}, {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"}, {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"}, {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"}]
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"}, "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"}}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
REST_FRAMEWORK = {"DEFAULT_AUTHENTICATION_CLASSES": ["notifications.authentication.ActivityJWTAuthentication"], "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"], "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema", "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination", "PAGE_SIZE": 25, "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle", "rest_framework.throttling.UserRateThrottle"], "DEFAULT_THROTTLE_RATES": {"anon": "30/min", "user": "300/min", "login": "10/min", "register": "5/hour", "refresh": "30/min", "test_send": "5/min", "provider_admin": "10/min"}, "EXCEPTION_HANDLER": "notifications.errors.exception_handler"}
SIMPLE_JWT = {"ACCESS_TOKEN_LIFETIME": timedelta(minutes=15), "REFRESH_TOKEN_LIFETIME": timedelta(days=1), "ROTATE_REFRESH_TOKENS": True, "BLACKLIST_AFTER_ROTATION": True}

SPECTACULAR_SETTINGS = {"TITLE": "NotifyHub API", "VERSION": "0.1.0", "SERVE_INCLUDE_SCHEMA": False}

CORS_ALLOWED_ORIGINS = [x.strip() for x in os.getenv("CORS_ALLOWED_ORIGINS", "").split(",") if x.strip()]

CSRF_TRUSTED_ORIGINS = [x.strip() for x in os.getenv("CSRF_TRUSTED_ORIGINS", "").split(",") if x.strip()]
if not DEBUG:
    if not CORS_ALLOWED_ORIGINS or any(not x.startswith("https://") or "*" in x for x in CORS_ALLOWED_ORIGINS):
        raise RuntimeError("Explicit HTTPS CORS_ALLOWED_ORIGINS are required in production")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = 31536000
    if os.getenv("TRUST_PROXY_SSL_HEADER", "false").lower() == "true":
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
