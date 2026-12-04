from functools import cache

from oidc_common.users import AppUsers


@cache
def app_users():
    """One per process: it keeps its Keycloak tokens until they expire."""
    return AppUsers.from_settings()
