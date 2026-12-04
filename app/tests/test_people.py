"""The People page: the app's admins invite and remove users. Keycloak is mocked."""

from unittest import mock

import jwt
import pytest
from django.contrib.auth import get_user_model
from django.contrib.sessions.backends.db import SessionStore
from django.urls import reverse
from oidc_common.auth import KeycloakOIDCBackend
from oidc_common.models import OIDCSession
from oidc_common.users import (
    DELETED,
    GRANTED,
    INVITED,
    InviteResult,
    KeycloakError,
    UserAdminError,
)

from testarealm.auth import Backend
from testarealm.views import may_be_invited

BACKEND = "testarealm.auth.Backend"
JO = "3f1c0000-0000-0000-0000-00000000a9e2"
SAM = "7d2e0000-0000-0000-0000-0000000b4c11"


def make_user(username, email, staff=False):
    return get_user_model().objects.create_user(
        username=username, email=email, first_name="X", last_name="Y", is_staff=staff
    )


@pytest.fixture
def admin(db):
    return make_user(JO, "jo.bloggs@example.gov.uk", staff=True)


@pytest.fixture
def admin_client(client, admin):
    client.force_login(admin, backend=BACKEND)
    return client


@pytest.fixture
def keycloak():
    fake = mock.Mock()
    fake.members.return_value = []
    with mock.patch("testarealm.views.app_users", return_value=fake):
        yield fake


def messages_on(response):
    return [str(m) for m in response.context["messages"]]


# --- who is an admin -------------------------------------------------------


def token(roles):
    claims = {"resource_access": {"testarealm-client": {"roles": roles}}}
    return jwt.encode(claims, "signature-not-checked-by-the-app!", algorithm="HS256")


@pytest.mark.parametrize(("roles", "staff"), [(["access", "admin"], True), (["access"], False)])
def test_sign_in_records_the_admin_role_on_is_staff(db, settings, roles, staff):
    user = make_user(SAM, "sam@example.gov.uk", staff=not staff)
    backend = Backend()
    with mock.patch.object(KeycloakOIDCBackend, "get_or_create_user", return_value=user):
        backend.get_or_create_user(token(roles), "id-token", {})
    user.refresh_from_db()
    assert user.is_staff is staff


def test_welcome_links_admins_to_people(admin_client):
    assert reverse("people") in admin_client.get("/").content.decode()


def test_welcome_has_no_people_link_for_others(client, db):
    client.force_login(make_user(SAM, "sam@example.gov.uk"), backend=BACKEND)
    assert reverse("people") not in client.get("/").content.decode()


# --- who may use the page ---------------------------------------------------


def test_people_sends_anyone_not_signed_in_to_keycloak(client, db, keycloak):
    response = client.get("/people/")
    assert response.status_code == 302
    assert response["Location"].startswith(reverse("oidc_authentication_init"))
    keycloak.members.assert_not_called()


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/people/"),
        ("post", "/people/invite/"),
        ("post", f"/people/{JO}/remove/"),
    ],
)
def test_people_refuses_anyone_who_isnt_an_admin(client, db, keycloak, method, path):
    client.force_login(make_user(SAM, "sam@example.gov.uk"), backend=BACKEND)
    data = {"email": "new@dsit.gov.uk", "first_name": "N", "last_name": "P"}
    response = getattr(client, method)(path, data)
    assert response.status_code == 403
    assert keycloak.mock_calls == []


def test_invite_and_remove_need_a_post(admin_client, keycloak):
    assert admin_client.get("/people/invite/").status_code == 405
    assert admin_client.get(f"/people/{SAM}/remove/").status_code == 405
    assert keycloak.mock_calls == []


# --- listing ------------------------------------------------------------------


def test_people_lists_members_with_remove_buttons(admin_client, keycloak):
    keycloak.members.return_value = [
        {"id": SAM, "email": "sam@example.gov.uk", "firstName": "Sam", "lastName": "Smith"},
        {"id": JO, "email": "jo.bloggs@example.gov.uk", "firstName": "Jo", "lastName": "Bloggs"},
    ]
    body = admin_client.get("/people/").content.decode()
    assert "Sam Smith" in body and "jo.bloggs@example.gov.uk" in body
    assert reverse("remove", args=[SAM]) in body
    # No button to remove yourself.
    assert reverse("remove", args=[JO]) not in body


def test_people_page_survives_keycloak_failing(admin_client, keycloak):
    keycloak.members.side_effect = KeycloakError("GET", "/groups", 403, "Request blocked")
    response = admin_client.get("/people/")
    assert response.status_code == 200
    assert "Request blocked" not in response.content.decode()
    assert any("Couldn't get the list" in m for m in messages_on(response))


# --- inviting -----------------------------------------------------------------


def test_invite_calls_the_shared_code_and_says_what_happened(admin_client, keycloak):
    keycloak.invite.return_value = InviteResult(SAM, INVITED)
    response = admin_client.post(
        "/people/invite/",
        {"email": " New.Person@DSIT.gov.uk ", "first_name": " New ", "last_name": "Person"},
        follow=True,
    )
    keycloak.invite.assert_called_once_with("new.person@dsit.gov.uk", "New", "Person")
    assert messages_on(response) == [
        "new.person@dsit.gov.uk has been emailed a link to set up their sign-in."
    ]


def test_invite_of_someone_with_a_sign_in_says_no_email(admin_client, keycloak):
    keycloak.invite.return_value = InviteResult(SAM, GRANTED)
    response = admin_client.post(
        "/people/invite/",
        {"email": "sam@dsit.gov.uk", "first_name": "Sam", "last_name": "Smith"},
        follow=True,
    )
    assert "No email was sent" in messages_on(response)[0]


@pytest.mark.parametrize(
    ("email", "allowed"),
    [
        ("jo@gov.uk", True),
        ("jo@dsit.gov.uk", True),
        ("jo@notgov.uk", False),
        ("jo@gov.uk.example.com", False),
        ("jo@example.com", False),
        ("", False),
    ],
)
def test_only_the_allowed_domains_may_be_invited(settings, email, allowed):
    settings.INVITE_EMAIL_DOMAINS = ["gov.uk"]
    assert may_be_invited(email) is allowed


def test_invite_outside_the_domains_never_reaches_keycloak(admin_client, keycloak):
    response = admin_client.post(
        "/people/invite/",
        {"email": "someone@example.com", "first_name": "S", "last_name": "O"},
        follow=True,
    )
    keycloak.invite.assert_not_called()
    assert messages_on(response) == ["You can only invite addresses at gov.uk."]


def test_invite_refused_by_the_shared_code_shows_its_reason(admin_client, keycloak):
    keycloak.invite.side_effect = UserAdminError("Enter their first and last name.")
    response = admin_client.post(
        "/people/invite/",
        {"email": "a@dsit.gov.uk", "first_name": "", "last_name": ""},
        follow=True,
    )
    assert messages_on(response) == ["Enter their first and last name."]


def test_invite_failed_in_keycloak_hides_the_detail(admin_client, keycloak):
    keycloak.invite.side_effect = KeycloakError("POST", "/users", 500, "stack trace")
    with mock.patch("testarealm.views.audit") as audit:
        response = admin_client.post(
            "/people/invite/",
            {"email": "a@dsit.gov.uk", "first_name": "A", "last_name": "B"},
            follow=True,
        )
    assert messages_on(response) == ["Something went wrong. Nothing was changed. Try again later."]
    # Logged for us, with who asked; not shown to them.
    audit.error.assert_called_once()
    assert "stack trace" in str(audit.error.call_args)
    assert JO in audit.error.call_args.args


# --- removing -----------------------------------------------------------------


def test_remove_ends_their_sessions_and_stops_their_user(admin_client, keycloak):
    keycloak.remove.return_value = DELETED
    sam = make_user(SAM, "sam@example.gov.uk")
    session = SessionStore()
    session["_auth_user_id"] = str(sam.pk)
    session.create()
    OIDCSession.objects.create(sid="kc-session", sub=SAM, session_key=session.session_key)

    response = admin_client.post(f"/people/{SAM}/remove/", follow=True)

    keycloak.remove.assert_called_once_with(SAM)
    assert not SessionStore().exists(session.session_key)
    assert not OIDCSession.objects.filter(sub=SAM).exists()
    sam.refresh_from_db()
    assert sam.is_active is False
    assert "can no longer use testarealm" in messages_on(response)[0]


def test_remove_of_an_admin_is_refused(admin_client, keycloak):
    keycloak.remove.side_effect = UserAdminError(
        "That person is an admin of this app, so they can't be removed here."
    )
    sam = make_user(SAM, "sam@example.gov.uk")
    response = admin_client.post(f"/people/{SAM}/remove/", follow=True)
    assert "is an admin" in messages_on(response)[0]
    sam.refresh_from_db()
    assert sam.is_active is True


def test_remove_needs_a_keycloak_id(admin_client, keycloak):
    assert admin_client.post("/people/not-an-id/remove/").status_code == 404
    keycloak.remove.assert_not_called()
