from oidc_common.auth import KeycloakOIDCBackend, client_roles


class Backend(KeycloakOIDCBackend):
    """
    The package's backend (which refuses anyone without the `access` role),
    plus: is_staff is true exactly when the person has testarealm-client's
    `admin` role, which members of /testarealm-client-admins get. Checked at
    every sign-in, so a change in Keycloak reaches the app at the next one.
    """

    def get_or_create_user(self, access_token, id_token, payload):
        user = super().get_or_create_user(access_token, id_token, payload)
        if user is not None:
            # Safe only because mozilla-django-oidc has just fetched this token
            # from Keycloak itself (see client_roles).
            is_admin = "admin" in client_roles(access_token, self.OIDC_RP_CLIENT_ID)
            if user.is_staff != is_admin:
                user.is_staff = is_admin
                user.save(update_fields=["is_staff"])
        return user
