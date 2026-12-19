import os
import sys
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def env_list(name, default=""):
    return [x.strip() for x in os.getenv(name, default).split(",") if x.strip()]


def env_int(name, default):
    raw = os.getenv(name, "").strip()
    return int(raw) if raw else default


# --- Core -------------------------------------------------------------------
# DEBUG is OFF unless explicitly enabled, so a forgotten variable can never expose debug tools
# or the development premium-activation endpoint in production.
DEBUG = env_bool("DEBUG", False)

SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production-0123456789abcdef"
    else:
        raise ImproperlyConfigured("SECRET_KEY must be set when DEBUG is False.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "127.0.0.1,localhost")
# Render sets this to the service's public hostname, so it works without any extra setting.
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME", "").strip()
if _render_host and _render_host not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(_render_host)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "core.apps.CoreConfig",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "DIRS": [],
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.debug",
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
    ]},
}]
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# --- Database ---------------------------------------------------------------
# DATABASE_URL (e.g. postgres://user:pass@host:5432/db?sslmode=require) or local SQLite.
_database_url = os.getenv("DATABASE_URL", "").strip()  # an empty "DATABASE_URL=" line means "not set"
if _database_url:
    DATABASES = {"default": dj_database_url.parse(_database_url, conn_max_age=600)}
else:
    DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": BASE_DIR / "db.sqlite3"}}

# --- Auth -------------------------------------------------------------------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    # Each refresh issues a new refresh token and revokes the old one, so a stolen refresh token
    # stops working as soon as the real user next refreshes. Logout revokes the token outright.
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
}

# Email is verified before a user can spend AI credits. Off by default in local development
# (the frontend has no verify page in dev), on in production.
REQUIRE_VERIFIED_EMAIL = env_bool("REQUIRE_VERIFIED_EMAIL", not DEBUG)
# When True, sign-up must send accept_terms=true (a timestamp is stored as proof of consent).
REQUIRE_TERMS_ACCEPTANCE = env_bool("REQUIRE_TERMS_ACCEPTANCE", False)

# --- Email (verification + password reset) ----------------------------------
# Development prints emails (with their links) to the backend terminal.
EMAIL_BACKEND = os.getenv("EMAIL_BACKEND", "").strip() or (
    "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend"
)
EMAIL_HOST = os.getenv("EMAIL_HOST", "").strip()
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "").strip() or "Infinite AI <noreply@localhost>"
# Links in emails point at the frontend, which must provide /verify-email and /reset-password pages.
FRONTEND_URL = (os.getenv("FRONTEND_URL", "").strip() or "http://localhost:5173").rstrip("/")

# --- i18n / static ----------------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Africa/Kampala"
USE_I18N = True
USE_TZ = True
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Cache (rate-limit counters) --------------------------------------------
# Throttle counters must be shared by every server process, otherwise "30 per hour" silently
# becomes "30 per hour per worker". Redis if REDIS_URL is set; otherwise a database table
# (create it once with `python manage.py createcachetable`); local memory only in development/tests.
REDIS_URL = os.getenv("REDIS_URL", "").strip()
if "test" in sys.argv:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
elif REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
elif DEBUG:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.db.DatabaseCache", "LOCATION": "django_cache"}}

# --- CORS / CSRF ------------------------------------------------------------
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# --- REST framework ---------------------------------------------------------
REST_FRAMEWORK = {
    # Without this, DRF treats "?format=pdf" as a renderer selector and returns 404 for the
    # export endpoints before our view runs.
    "URL_FORMAT_OVERRIDE": None,
    "DEFAULT_AUTHENTICATION_CLASSES": ("rest_framework_simplejwt.authentication.JWTAuthentication",),
    "DEFAULT_PERMISSION_CLASSES": ("rest_framework.permissions.IsAuthenticated",),
    # Only a generous per-user/per-IP daily cap by default. Sign-up, login and AI have their own
    # scoped limits below. (A tight anonymous per-IP limit locks out users who share one mobile
    # network IP.)
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "user": os.getenv("THROTTLE_USER", "2000/day"),
        "register": os.getenv("THROTTLE_REGISTER", "60/hour"),
        "login": os.getenv("THROTTLE_LOGIN", "120/hour"),
        "ai": os.getenv("THROTTLE_AI", "30/hour"),
        "reset": os.getenv("THROTTLE_RESET", "10/hour"),
        "verify": os.getenv("THROTTLE_VERIFY", "10/hour"),
    },
    "NUM_PROXIES": env_int("NUM_PROXIES", None),
}

# --- AI ---------------------------------------------------------------------
# Both providers speak the OpenAI chat-completions API.
AI_PROVIDER = os.getenv("AI_PROVIDER", "openai").strip().lower()
if AI_PROVIDER == "groq":
    AI_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
    AI_BASE_URL = "https://api.groq.com/openai/v1"
    AI_MODEL = os.getenv("AI_MODEL", "").strip() or "openai/gpt-oss-120b"
else:
    AI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
    AI_BASE_URL = None
    AI_MODEL = os.getenv("AI_MODEL", "").strip() or os.getenv("OPENAI_MODEL", "").strip() or "gpt-4.1-mini"
# Model that can read images (job-advert photos). Groq: a Llama 4 vision model; OpenAI: the normal model.
AI_VISION_MODEL = os.getenv("AI_VISION_MODEL", "").strip() or (
    "meta-llama/llama-4-scout-17b-16e-instruct" if AI_PROVIDER == "groq" else AI_MODEL)
MAX_ADVERT_IMAGE_BYTES = env_int("MAX_ADVERT_IMAGE_BYTES", 5 * 1024 * 1024)
AI_TIMEOUT_SECONDS = env_int("AI_TIMEOUT_SECONDS", 60)

# --- Job feeds (ReliefWeb + Jooble) -------------------------------------------------------------
# Both are optional: with no keys set, the Jobs page simply stays empty.
RELIEFWEB_APPNAME = os.getenv("RELIEFWEB_APPNAME", "").strip()   # must be requested from ReliefWeb
JOOBLE_API_KEY = os.getenv("JOOBLE_API_KEY", "").strip()         # free, requested from Jooble
JOB_COUNTRY = os.getenv("JOB_COUNTRY", "Uganda").strip()
# Jooble is queried once per keyword; free keys have a small request allowance, so keep the list short.
JOOBLE_KEYWORDS = env_list("JOOBLE_KEYWORDS", "software developer,accountant,nurse,teacher,engineer,"
                                              "marketing,administrator,finance")
JOOBLE_MAX_QUERIES = env_int("JOOBLE_MAX_QUERIES", 6)
JOB_FETCH_TIMEOUT = env_int("JOB_FETCH_TIMEOUT", 10)
JOB_KEEP_DAYS = env_int("JOB_KEEP_DAYS", 60)
# Secret that lets an external scheduler call POST /api/jobs/refresh/. Leave empty to disable that endpoint.
JOBS_REFRESH_TOKEN = os.getenv("JOBS_REFRESH_TOKEN", "").strip()
AI_MONTHLY_LIMIT_FREE = env_int("AI_MONTHLY_LIMIT_FREE", 5)
AI_MONTHLY_LIMIT_PREMIUM = env_int("AI_MONTHLY_LIMIT_PREMIUM", 100)

# --- Production hardening ---------------------------------------------------
if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 0)
    SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
    SECURE_CONTENT_TYPE_NOSNIFF = True

# --- Error monitoring (optional) ----------------------------------------------
SENTRY_DSN = os.getenv("SENTRY_DSN", "").strip()
if SENTRY_DSN:
    import sentry_sdk

    # Personal data (IP, cookies, user details) is not sent unless you opt in, which is the default
    # in every Sentry SDK version, so no option is passed for it.
    sentry_sdk.init(dsn=SENTRY_DSN, traces_sample_rate=0.0, environment="development" if DEBUG else "production")

# --- Logging ----------------------------------------------------------------
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s: %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": os.getenv("LOG_LEVEL", "INFO")},
}