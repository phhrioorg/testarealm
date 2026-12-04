"""
testarealm: a standalone app with a Keycloak realm of its own.

People sign in through Keycloak (realm `testarealm`, which sends them on to
`user-hub`) using django-oidc-common. Once signed in they see a welcome page.
That's all the app does.

Every value that differs between environments comes from the environment.
On the server, /opt/testarealm/deploy.sh writes them to the container's
environment file (terraform/user_data.sh.tftpl).
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    value = os.environ.get(name, default)
    if value is None:
        raise ImproperlyConfigured(f"Set the environment variable {name}.")
    return value


DEBUG = env("DJANGO_DEBUG", "False") == "True"
# No default outside DEBUG: a guessable key would let anyone forge sessions.
SECRET_KEY = env("DJANGO_SECRET_KEY", "dev-only-not-secret" if DEBUG else None)
# The app's own hostname, e.g. testarealm.gcu.nonprod.security.gov.uk.
APP_HOST = env("APP_HOST", "localhost")
ALLOWED_HOSTS = [APP_HOST]
CSRF_TRUSTED_ORIGINS = [f"https://{APP_HOST}"]

ROOT_URLCONF = "testarealm.urls"
WSGI_APPLICATION = "testarealm.wsgi.application"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "mozilla_django_oidc",
    "oidc_common",
]

MIDDLEWARE = [
    "oidc_common.middleware.HealthCheckMiddleware",  # must be first
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
            ],
        },
    }
]

# --- Database ------------------------------------------------------------
# SQLite. On the server it's on a Docker volume (/data), so it survives the
# container being replaced. Sessions live here: back-channel logout ends them
# by deleting rows.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": env("SQLITE_PATH", str(BASE_DIR / "db.sqlite3")),
    }
}

# --- Keycloak ------------------------------------------------------------
# Non-production: https://gcu.nonprod.security.gov.uk
# Production:     https://gcu.service.security.gov.uk
KEYCLOAK_BASE_URL = env("KEYCLOAK_BASE_URL", "https://gcu.nonprod.security.gov.uk").rstrip("/")
# The app's own realm (a spoke), never user-hub.
KEYCLOAK_REALM = env("KEYCLOAK_REALM", "testarealm")
OIDC_RP_CLIENT_ID = env("OIDC_RP_CLIENT_ID", "testarealm-client")
OIDC_RP_CLIENT_SECRET = env("OIDC_RP_CLIENT_SECRET")

REALM_URL = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}"
OIDC_OP_AUTHORIZATION_ENDPOINT = f"{REALM_URL}/protocol/openid-connect/auth"
OIDC_OP_TOKEN_ENDPOINT = f"{REALM_URL}/protocol/openid-connect/token"
OIDC_OP_USER_ENDPOINT = f"{REALM_URL}/protocol/openid-connect/userinfo"
OIDC_OP_JWKS_ENDPOINT = f"{REALM_URL}/protocol/openid-connect/certs"
OIDC_OP_LOGOUT_ENDPOINT = f"{REALM_URL}/protocol/openid-connect/logout"

OIDC_RP_SIGN_ALGO = "RS256"
OIDC_RP_SCOPES = "openid email profile"
OIDC_USE_PKCE = True  # Keycloak requires it
OIDC_STORE_ID_TOKEN = True  # needed to sign out of Keycloak
OIDC_VERIFY_SSL = True
# Not on the portal: signing out lands on the package's own /logged-out/ page.
SSO_MODE = "both"
# Only people with testarealm-client's `access` role (members of
# testarealm-client-users) get in. That's the package's default; stated here
# so nobody turns it off by accident.
OIDC_REQUIRED_ROLE = "access"

AUTHENTICATION_BACKENDS = ("oidc_common.auth.KeycloakOIDCBackend",)
LOGIN_URL = "oidc_authentication_init"
LOGIN_REDIRECT_URL = "welcome"
# A path, not a URL name, and a page that doesn't need sign-in.
LOGIN_REDIRECT_URL_FAILURE = "/no-access/"

# --- Behind Caddy, which ends HTTPS ---------------------------------------
USE_X_FORWARDED_HOST = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SAMESITE = "Lax"  # the sign-in callback needs the cookie
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SESSION_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SECURE_HSTS_SECONDS = 0 if DEBUG else 31536000
X_FRAME_OPTIONS = "DENY"
# Caddy redirects HTTP to HTTPS before anything reaches Django.
SILENCED_SYSTEM_CHECKS = ["security.W008"]

LANGUAGE_CODE = "en-gb"
TIME_ZONE = "Europe/London"
USE_TZ = True

# Everything to stdout: `docker logs app` on the server. oidc_common.auth logs
# refused sign-ins as warnings, with the reason.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
    "loggers": {
        "django": {"handlers": ["console"], "level": "WARNING", "propagate": False},
    },
}
