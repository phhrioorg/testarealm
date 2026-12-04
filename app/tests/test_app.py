import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.contrib.auth import get_user_model
from django.core import checks
from django.urls import reverse

APP_DIR = Path(__file__).resolve().parent.parent
BACKEND = "testarealm.auth.Backend"


@pytest.fixture
def person(db):
    # As the package makes it: the username is the person's Keycloak ID (sub).
    return get_user_model().objects.create_user(
        username="3f1c0000-0000-0000-0000-00000000a9e2",
        email="jo.bloggs@example.gov.uk",
        first_name="Jo",
        last_name="Bloggs",
    )


def test_health_check_answers_any_host(client):
    # Probes by IP address, which isn't in ALLOWED_HOSTS.
    response = client.get("/healthz/", HTTP_HOST="10.0.1.23")
    assert response.status_code == 200


def test_welcome_sends_anyone_not_signed_in_to_keycloak(client, db):
    response = client.get("/")
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("oidc_authentication_init"))


def test_sign_in_starts_at_the_apps_own_realm_with_pkce(client, db, settings):
    response = client.get(reverse("oidc_authentication_init"))
    assert response.status_code == 302
    location = response["Location"]
    assert location.startswith(
        f"{settings.KEYCLOAK_BASE_URL}/realms/testarealm/protocol/openid-connect/auth?"
    )
    assert "client_id=testarealm-client" in location
    assert "code_challenge_method=S256" in location


def test_welcome_greets_the_signed_in_person(client, person):
    client.force_login(person, backend=BACKEND)
    response = client.get("/")
    assert response.status_code == 200
    body = response.content.decode()
    assert "Welcome, Jo" in body
    assert "jo.bloggs@example.gov.uk" in body
    assert reverse("logout") in body


def test_no_access_page_needs_no_sign_in(client, db):
    response = client.get("/no-access/")
    assert response.status_code == 403
    assert "don't have access" in response.content.decode()


def test_logged_out_page_needs_no_sign_in(client, db):
    assert client.get("/logged-out/").status_code == 200


def test_sign_out_ends_the_keycloak_session_and_returns_here(client, person, settings):
    client.force_login(person, backend=BACKEND)
    session = client.session
    session["oidc_id_token"] = "the-id-token"
    session.save()

    # A GET only shows a confirm button; it never signs anyone out.
    assert client.get("/logout/").status_code == 200
    assert client.get("/").status_code == 200

    response = client.post("/logout/")
    assert response.status_code == 302
    location = response["Location"]
    assert location.startswith(settings.OIDC_OP_LOGOUT_ENDPOINT + "?")
    assert "id_token_hint=the-id-token" in location
    # SSO_MODE "both": Keycloak sends the browser back to this app's own page.
    assert "post_logout_redirect_uri=http%3A%2F%2Ftestserver%2Flogged-out%2F" in location
    assert client.get("/").status_code == 302


def test_package_checks_are_happy(settings):
    # oidc_common.W001 (no PKCE) and W002 (no required role) must stay quiet.
    ids = {m.id for m in checks.run_checks()}
    assert not {i for i in ids if i.startswith("oidc_common.")}


def test_refused_sign_in_lands_on_a_public_page(settings):
    assert settings.LOGIN_REDIRECT_URL_FAILURE == "/no-access/"


def test_production_settings_refuse_a_missing_secret_key():
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DJANGO_", "OIDC_"))}
    env.update(
        {
            "DJANGO_DEBUG": "False",
            "OIDC_RP_CLIENT_SECRET": "x",
            "OIDC_HUB_CLIENT_SECRET": "x",
            "DJANGO_SETTINGS_MODULE": "testarealm.settings",
        }
    )
    result = subprocess.run(
        [sys.executable, "-c", "import django; django.setup()"],
        cwd=APP_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY" in result.stderr
