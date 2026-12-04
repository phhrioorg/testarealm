import logging

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.sessions.backends.db import SessionStore
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from oidc_common.models import OIDCSession
from oidc_common.users import (
    ALREADY,
    DELETED,
    GRANTED,
    INVITED,
    NOT_MEMBER,
    REINVITED,
    REMOVED,
    KeycloakError,
    UserAdminError,
)

from .keycloak_users import app_users
from .permissions import app_admin_required

audit = logging.getLogger("testarealm.audit")

INVITE_MESSAGES = {
    INVITED: "{email} has been emailed a link to set up their sign-in.",
    REINVITED: "{email} hadn't finished setting up their sign-in, so they've been emailed again.",
    GRANTED: "{email} already had a sign-in, and can now use testarealm. No email was sent.",
    ALREADY: "{email} could already use testarealm. Nothing changed.",
}

REMOVE_MESSAGES = {
    DELETED: "They can no longer use testarealm, and their testarealm account has been deleted.",
    REMOVED: "They can no longer use testarealm.",
    NOT_MEMBER: "They didn't have access to testarealm. Nothing changed.",
}


@login_required
def welcome(request):
    """Anyone not signed in is sent to Keycloak first."""
    return render(request, "welcome.html")


def no_access(request):
    """Where a refused sign-in lands. Must not need sign-in, or the browser loops."""
    return render(request, "no_access.html", status=403)


def may_be_invited(email):
    """At one of INVITE_EMAIL_DOMAINS, or a subdomain of one."""
    domain = email.rpartition("@")[2]
    return any(domain == d or domain.endswith("." + d) for d in settings.INVITE_EMAIL_DOMAINS)


@app_admin_required
def people(request):
    """Who has access, with the invite form and a Remove button for each."""
    try:
        members = sorted(app_users().members(), key=lambda m: (m.get("email") or "").lower())
    except KeycloakError as e:
        audit.error("list members for %s failed: %s", request.user.username, e)
        messages.error(request, "Couldn't get the list of people from Keycloak. Try again later.")
        members = None
    return render(
        request,
        "people.html",
        {"members": members, "domains": settings.INVITE_EMAIL_DOMAINS},
    )


@app_admin_required
@require_POST
def invite(request):
    email = request.POST.get("email", "").strip().lower()
    first = request.POST.get("first_name", "").strip()
    last = request.POST.get("last_name", "").strip()

    if not may_be_invited(email):
        messages.error(
            request,
            "You can only invite addresses at " + ", ".join(settings.INVITE_EMAIL_DOMAINS) + ".",
        )
        return redirect("people")

    try:
        result = app_users().invite(email, first, last)
    except UserAdminError as e:
        # Refused for a reason the person asking can fix. The message is safe to show.
        audit.warning("invite %s by %s refused: %s", email, request.user.username, e)
        messages.error(request, str(e))
        return redirect("people")
    except KeycloakError as e:
        # Keycloak refused or failed. Don't show the detail; log it.
        audit.error("invite %s by %s failed: %s", email, request.user.username, e)
        messages.error(request, "Something went wrong. Nothing was changed. Try again later.")
        return redirect("people")

    audit.info(
        "invite %s (%s) by %s: %s", email, result.user_id, request.user.username, result.outcome
    )
    messages.success(request, INVITE_MESSAGES[result.outcome].format(email=email))
    return redirect("people")


def end_sessions(user_id):
    """Sign them out of this app now. Keycloak only checks access at sign-in."""
    rows = OIDCSession.objects.filter(sub=user_id)
    for row in rows:
        SessionStore(session_key=row.session_key).delete()
    rows.delete()


@app_admin_required
@require_POST
def remove(request, user_id):
    user_id = str(user_id)
    try:
        outcome = app_users().remove(user_id)
    except UserAdminError as e:  # they're an admin of the app
        messages.error(request, str(e))
        return redirect("people")
    except KeycloakError as e:
        audit.error("remove %s by %s failed: %s", user_id, request.user.username, e)
        messages.error(request, "Something went wrong. Try again later.")
        return redirect("people")

    end_sessions(user_id)
    get_user_model().objects.filter(username=user_id).update(is_active=False)
    audit.info("remove %s by %s: %s", user_id, request.user.username, outcome)
    messages.success(request, REMOVE_MESSAGES[outcome])
    return redirect("people")
