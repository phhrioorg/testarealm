# Changes needed in keycloak-sso for testarealm

testarealm signs people in through our Keycloak, in a realm of its own called `testarealm`. That realm, its client and its firewall rules live in the **keycloak-sso** repository, not here. This list is everything a Keycloak administrator does there, in order. Nothing in keycloak-sso has been changed yet.

testarealm only signs people in. It doesn't call Keycloak's Admin API, and it isn't on the portal. So:

- it needs **no** service account rights and **no** entry in `admin_api_cidrs.py`;
- it is **not** a self-service app (`self_service_apps`) and needs **no** hub client in `user-hub`. If it's later made to invite its own users, follow keycloak-sso's `docs/Keycloak-Management/Adding a standalone app and realm to Keycloak.md`.

| What | Value |
|---|---|
| Realm | `testarealm` |
| Client | `testarealm-client` (confidential, standard flow, PKCE) |
| App's address, non-production | `https://testarealm.gcu.nonprod.security.gov.uk` |
| App's address, production | `https://testarealm.gcu.service.security.gov.uk` |
| Who may sign in | Members of `/testarealm-client-users`, which grants `testarealm-client/access` |
| Admins | Members of `/testarealm-client-admins` (none yet; optional) |

The app's address is always `testarealm.` followed by Keycloak's own host, so the Terraform below works it out from `var.public_url` and is the same in both environments.

## 1. Terraform (`keycloak-sso/terraform`)

Three files: one new, two with a one-line change.

### 1.1 New file: `realm-testarealm.tf`

```hcl
# testarealm: a standalone app (not on the portal) in a realm of its own.
# It only signs people in; it doesn't call the Admin API.
# The app: https://github.com/phhrioorg/testarealm
# Only settings that differ from Keycloak's defaults are set here.
locals {
  # testarealm.<Keycloak's host>, e.g. testarealm.gcu.nonprod.security.gov.uk.
  testarealm_url = "https://testarealm.${regex("^https?://([^/:]+)", var.public_url)[0]}"

  realm_testarealm = {
    # No `portal = true`: the portal has no client here.
    realm = {
      display_name              = "testarealm"
      verify_email              = true
      login_theme               = "govuk"
      email_theme               = "govuk"
      revoke_refresh_token      = true
      admin_permissions_enabled = true # one-app-realms.tf's admin rights are Admin Permissions
      attributes                = { adminEventsExpiration = "604800" }
      smtp_server               = local.smtp_server
    }
    events = {
      events_enabled               = true
      events_expiration            = 604800
      events_listeners             = ["jboss-logging", "email"]
      enabled_event_types          = local.all_event_types
      admin_events_enabled         = true
      admin_events_details_enabled = true
    }
    flows = {
      "first broker login - create only" = {
        description = "Create the account on first sign-in; never link an existing one"
        executions = [
          { authenticator = "idp-review-profile", requirement = "REQUIRED", priority = 10 },
          { authenticator = "idp-create-user-if-unique", requirement = "REQUIRED", priority = 20 },
        ]
      }
      "after hub sign-in" = {
        description = "Steps after each sign-in at user-hub"
        executions  = [{ authenticator = "allow-access-authenticator", requirement = "REQUIRED", priority = 20 }]
      }
    }
    bindings = { first_broker_login_flow = "first broker login - create only", post_broker_login_flow = "after hub sign-in" }
    clients = {
      "testarealm-client" = {
        access_type                = "CONFIDENTIAL"
        name                       = "testarealm"
        description                = "Standalone test app; signs people in only"
        standard_flow_enabled      = true
        pkce_code_challenge_method = "S256"
        valid_redirect_uris        = ["${local.testarealm_url}/oidc/callback/"]
        web_origins                = [local.testarealm_url]
        root_url                   = "${local.testarealm_url}/"
        base_url                   = "${local.testarealm_url}/"
        always_display_in_console  = true
        backchannel_logout_url     = "${local.testarealm_url}/oidc/backchannel-logout/"
        # Not on the portal: signing out ends on the app's own page (SSO_MODE = "both").
        valid_post_logout_redirect_uris = ["${local.testarealm_url}/logged-out/"]
        extra_config                    = { "frontchannel.logout.session.required" = "true" }
        # `roles` puts testarealm-client/access in the token; the app refuses sign-in without it.
        default_scopes     = ["web-origins", "acr", "roles", "profile", "basic", "email"]
        full_scope_allowed = false
      }
    }
    default_roles = ["uma_authorization", "account/manage-account", "account/view-profile"]
    roles = {
      "testarealm-client/access" = { description = "Can open this application" }
    }
    # Users and admins groups, and admins' rights over the app and its members
    # only, as in the other one-app realms (one-app-realms.tf).
    groups        = local.one_app_admin["testarealm-client"].groups
    authorization = local.one_app_admin["testarealm-client"].authorization
  }
}
```

How it differs from `realm-standalone.tf`, which it's based on:

- **No `portal = true`.**
- **No service account.** `service_accounts_enabled`, `service_account_roles`, `scope_mappings = local.gcu_app_scope` and the `service_account` default scope are left out. The app never calls the Admin API, so its secret can only sign people in.
- **PKCE is required** of the client (`pkce_code_challenge_method = "S256"`). The app always sends it (`OIDC_USE_PKCE = True`).
- **Signing out ends on the app's own `/logged-out/` page**, not the portal's.
- **Addresses come from `var.public_url`**, so the same file is right in both environments.

### 1.2 `main.tf`: register the realm

Add one line to `realm_files`:

```hcl
  realm_files = {
    "both-ways"  = local.realm_both_ways
    "GCU"        = local.realm_gcu
    "master"     = local.realm_master
    "sso-test"   = local.realm_sso_test
    "standalone" = local.realm_standalone
    "testarealm" = local.realm_testarealm # new
    "user-hub"   = local.realm_user_hub
  }
```

Because `testarealm` isn't `master` or `user-hub`, `hub.tf` treats it as a spoke and creates these by itself:

- the broker client `broker-testarealm` in `user-hub`;
- the `hub` identity provider in `testarealm`;
- the flows that send browser sign-in to `user-hub` and refuse every other way in.

### 1.3 `one-app-realms.tf`: the users and admins groups

Add the client to the list (**not** to `self_service_apps`):

```hcl
    for c in ["sso-test-app-client", "standalone-app-client", "both-ways-app-client", "testarealm-client"] : c => {
```

That creates `/testarealm-client-users`, which gives `testarealm-client/access`, and `/testarealm-client-admins`, plus the admins' Admin Permissions.

### 1.4 Plan and apply, in each environment

```sh
cd keycloak-sso/terraform
terraform plan
```

The plan should **create** only:

- in `testarealm`: the realm, its client, the `access` role, the two groups, the two flows, the Admin Permissions policies and permissions, the `hub` identity provider and the hub flows and bindings;
- in `user-hub`: the broker client `broker-testarealm`.

It should **change nothing** in any other realm. Then `terraform apply`. Do non-production first.

## 2. CDK (`keycloak-sso/cdk`)

### 2.1 Let people sign in from anywhere: `cdk/cdn/cdn_stack/us_east_1_stack.py`

The public firewall (WAF) only lets browser sign-in, and the browser's sign-out, through for the realms in `PUBLIC_BROWSER_LOGIN_REALMS`. That covers `/realms/testarealm/protocol/openid-connect/auth`, `…/logout` and `/realms/testarealm/broker/hub/…`. For every other realm, those addresses only work from the office, VPN and Zscaler.

- **Only testing from the office or VPN:** change nothing. Sign-in works from there already, as for `sso-test`.
- **People sign in from anywhere:** add the realm:

  ```python
  PUBLIC_BROWSER_LOGIN_REALMS = ("GCU", "user-hub", "testarealm")
  ```

  This also puts the realm's sign-in under the per-address rate limit.

The app's own server-to-server calls (token, userinfo, certs and discovery) are already open for every realm, so they need nothing.

### 2.2 Nothing in `admin_api_cidrs.py`

The app doesn't call the Admin API. If that changes, add the server's address, which is this repo's Terraform output `public_ip`.

### 2.3 Deploy (only if 2.1 changed)

```sh
cd cdk/cdn && source .venv/bin/activate
export ENVIRONMENT=KEYCLOAK_DEV && . ../../docs/scripts/cdk-init.sh
cdk context --clear
aws-vault exec kk-dev -- cdk diff KeycloakCdnUsEast1Stack   # only the browser-login regex sets should change
aws-vault exec kk-dev -- cdk deploy KeycloakCdnUsEast1Stack
```

For production, use `ENVIRONMENT=KEYCLOAK_PROD` and the production profile.

Nothing else in CDK changes. Keycloak can already reach the app for back-channel logout (outbound HTTPS is open), and the app's server accepts HTTPS from anywhere.

## 3. In the Keycloak admin console

A Keycloak admin, at `https://gcuadmins.<Keycloak host>/admin/master/console/`, from the office, VPN or Zscaler.

### 3.1 Copy the client secret into the app's AWS account

1. Realm **testarealm → Clients → `testarealm-client` → Credentials**, and copy the **Client secret**.
2. Put it straight into an SSM parameter in the app's AWS account: `/testarealm/dev/oidc-client-secret`, or `/testarealm/prod/oidc-client-secret`. It's this repo's Terraform output `client_secret_parameter`. Type it at the prompt rather than on the command line, so it isn't saved in your shell history:

   ```sh
   read -rs SECRET && aws ssm put-parameter --region eu-west-2 \
     --name /testarealm/dev/oidc-client-secret --type SecureString \
     --overwrite --value "$SECRET"; unset SECRET
   ```

   Never send it by email or chat. If you can't reach the app's account, give it to whoever can through a secret store.

If the secret is ever regenerated in Keycloak, do this again, then run `scripts/redeploy.sh dev` (README, "Changing the client secret").

### 3.2 Give the first people access

Nobody can use the app until they're in `/testarealm-client-users`. For each person:

1. **They sign in once** at the app's address. They land on "You don't have access to testarealm". That's expected: signing in has created their `testarealm` account, linked to their `user-hub` sign-in.

   If they've never had a `user-hub` sign-in, they can't do this step. Create and link their accounts by hand, as in keycloak-sso's `docs/Keycloak-Management/Adding Keycloak and app admins.md`, "Someone completely new", with `testarealm` in place of `both-ways`. Put their `user-hub` account in no group.
2. **You add them:** choose **testarealm** in the realm selector, then **Groups → `testarealm-client-users` → Members → Add member**, tick them, and select **Add**.
3. **They select "Try again"** on the app's page. They see "Welcome, *name*".

To take access away, remove them from the group. It takes effect at their next sign-in, not in a session they already have.

**App admins (optional).** Members of `/testarealm-client-admins` can change the app's client and its users' accounts in the realm's admin console. The app itself doesn't use admins. Leave the group empty unless someone needs that.

## 4. Check it worked

1. **Discovery:** `curl -s https://<Keycloak host>/realms/testarealm/.well-known/openid-configuration | head -c 200` returns JSON, from anywhere.
2. **Sign-in:** opening the app's address sends you to the `user-hub` sign-in page. A CloudFront "Request blocked" page means you're outside the office or VPN, and 2.1 isn't done.
3. **Access:** someone in `/testarealm-client-users` sees "Welcome". Someone not in it sees "You don't have access", and the app's log shows the warning `lacks client role 'access' on testarealm-client`.
4. **Sign-out:** **Sign out** ends on the app's "Signed out" page. Opening the app again asks for sign-in at `user-hub`.
5. **Events:** in the realm, **Events → User events** shows the `LOGIN` and `LOGOUT` events for `testarealm-client`.

## When it goes wrong

| What you see | Cause |
|---|---|
| Keycloak: "Invalid parameter: redirect_uri" | The app's address doesn't match the client's `valid_redirect_uris`. Check `var.public_url` and that the app is at `testarealm.<Keycloak host>` |
| Keycloak: "Invalid redirect uri" after signing out | `valid_post_logout_redirect_uris` doesn't match `https://<app>/logged-out/` |
| "User with email … already exists" | Someone created a `testarealm` account by hand without linking it. Link it, or delete it and have them sign in again |
| App: "You don't have access" for someone in the group | They were added after signing in. Select **Try again**, which signs them in afresh. Or `roles` is missing from the client's default scopes |
| App log (`docker logs app`): `invalid_client` or `unauthorized_client` | The secret in SSM isn't the client's current secret, or the app hasn't been redeployed since it changed |
| CloudFront "Request blocked" on `/realms/testarealm/…` | Signing in from outside the office or VPN without 2.1 |
