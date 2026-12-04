from django.contrib.auth.decorators import login_required
from django.shortcuts import render


@login_required
def welcome(request):
    """The only page: anyone not signed in is sent to Keycloak first."""
    return render(request, "welcome.html")


def no_access(request):
    """Where a refused sign-in lands. Must not need sign-in, or the browser loops."""
    return render(request, "no_access.html", status=403)
