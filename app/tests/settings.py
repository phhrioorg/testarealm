"""The app's own settings, with test values. Never calls Keycloak."""

import os

os.environ.setdefault("DJANGO_SECRET_KEY", "tests-only")
os.environ.setdefault("APP_HOST", "testserver")
os.environ.setdefault("OIDC_RP_CLIENT_SECRET", "tests-only")
os.environ.setdefault("OIDC_HUB_CLIENT_SECRET", "tests-only")
os.environ.setdefault("INVITE_EMAIL_DOMAINS", "gov.uk")

from testarealm.settings import *  # noqa: E402,F403

DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
