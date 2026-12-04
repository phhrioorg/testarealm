from django.urls import include, path

from . import views

urlpatterns = [
    # Sign-in and its callback: /oidc/authenticate/, /oidc/callback/
    path("oidc/", include("mozilla_django_oidc.urls")),
    # Sign-out and Keycloak's logout notices: /logout/, /logged-out/,
    # /oidc/backchannel-logout/
    path("", include("oidc_common.urls")),
    path("", views.welcome, name="welcome"),
    path("no-access/", views.no_access, name="no_access"),
    # The app's admins only.
    path("people/", views.people, name="people"),
    path("people/invite/", views.invite, name="invite"),
    path("people/<uuid:user_id>/remove/", views.remove, name="remove"),
]
