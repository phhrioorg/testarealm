# Changes needed in keycloak-sso for testarealm

testarealm signs people in through our Keycloak, in a realm of its own called `testarealm`. Its admins invite and remove its users on the app's People page. The realm, its clients and the firewall rules live in the **keycloak-sso** repository, not here.

**A Keycloak administrator follows keycloak-sso's guide, `docs/Keycloak-Management/Adding a standalone app and realm to Keycloak.md`, exactly as written.** The guide uses testarealm as its example, so every name, address and code block in it is testarealm's. This page lists the values to check before you start, and what's specific to testarealm.

## Before you start: check the values

The guide was written for the server as first deployed: production Keycloak, at `https://testarealm.isitdevops.com`. In this repository's `terraform/`, with the workspace the server was built in:

```sh
terraform output app_url                       # the guide's local.testarealm_url (without the "/")
terraform output public_ip                     # the guide's address in admin_api_cidrs.py (section 2.1)
terraform output client_secret_parameter       # where testarealm-client's secret goes (section 3.1)
terraform output hub_client_secret_parameter   # where testarealm-hub's secret goes (section 3.1)
```

If any differs from the guide, use the output. If the server is built against **non-production** Keycloak, do the guide in that Keycloak, and put the address under `KEYCLOAK_DEV` in `admin_api_cidrs.py`.

| What | Value |
|---|---|
| Realm | `testarealm` |
| Client | `testarealm-client` (confidential, PKCE, with a service account) |
| Hub client, for invites | `testarealm-hub`, in `user-hub` |
| Who may sign in | Members of `/testarealm-client-users` (role `testarealm-client/access`) |
| Who may invite and remove | Members of `/testarealm-client-admins` (role `testarealm-client/admin`) |
| Hub accounts the app creates | `/testarealm-client-managed`, in `user-hub` |
| Server's address | Terraform output `public_ip` (an Elastic IP; kept when the server is replaced) |

## What's specific to testarealm

- **Section 1.1:** keep the `admin` role and the `merge` on the admins group. testarealm shows the People page only to people with `testarealm-client/admin`.
- **Section 2.1:** the address is the server's Elastic IP, not a NAT gateway. It doesn't change when the server is rebuilt, only if the Elastic IP is destroyed (`terraform destroy`).
- **Section 2.2:** add `testarealm` to `PUBLIC_BROWSER_LOGIN_REALMS` if people sign in from outside the office or VPN.
- **Section 3.1:** the two secrets go in SSM, using the commands in the guide. Then whoever looks after the server runs `scripts/redeploy.sh <workspace>` (README). Until both are there, the app doesn't start: `deploy.sh` stops and names the missing parameter.
- **Section 3.2:** once the first admin is in both groups and signs in again, they see **Manage who can use it** on the welcome page. They invite everyone else from there.
- **Section 4, the set-up email:** testarealm doesn't pass `email_redirect_uri`, so new people finish set-up on `user-hub`'s own page and then open the app's address themselves.

## Check it worked

After the guide's section 3.4 (`self_service_check.py`, every line PASS):

1. **Sign-in:** the first admin opens the app's address, signs in at `user-hub`, and sees "Welcome" and **Manage who can use it**.
2. **The People page** lists the first admin. If it says "Couldn't get the list of people from Keycloak", see the table below.
3. **Invite** an address you can read. A new person gets Keycloak's set-up email. Someone who already has a `user-hub` sign-in gets none, and can sign in straight away.
4. **Sign in as them.** They see "Welcome", with no People link.
5. **Remove them** on the People page. Their open session ends at once, and signing in again shows "You don't have access".
6. **Events:** in `testarealm`, **Events → Admin events** shows the changes by `service-account-testarealm-client`; in `user-hub`, by `service-account-testarealm-hub`.

## When it goes wrong

The app logs each invite and removal, and each failure with Keycloak's reply, as `testarealm.audit`. On the server: `sudo docker logs app`.

| What you see | Cause |
|---|---|
| Keycloak: "Invalid parameter: redirect_uri" | The app's address doesn't match `local.testarealm_url` in `realm-testarealm.tf` |
| App: "You don't have access" for someone in the group | They were added after signing in. Select **Try again**, which signs them in afresh |
| An admin has no **Manage who can use it** link | They're not in `/testarealm-client-admins`, the `admin` role isn't on that group, or they haven't signed in since being added |
| Log: `KeycloakError … 403` with an HTML "Request blocked" page | The server's address isn't in `admin_api_cidrs.py` for both `testarealm` and `user-hub`, or the CDK change isn't deployed |
| Log: `KeycloakError POST token -> 401` | A secret in SSM isn't the client's current one, or the app hasn't been redeployed since it changed |
| Log: `KeycloakError … 403` with a JSON body | Keycloak refused: check section 1.3's lists, and that the service account is in `/testarealm-client-service`. Run `self_service_check.py` |
| Page: "Group … doesn't exist in …" | Section 1.3 or 1.4 isn't applied in this Keycloak |
| Removing someone: "That person is an admin of this app" | By design. A Keycloak administrator removes admins |
| CloudFront "Request blocked" on `/realms/testarealm/…` in the browser | Signing in from outside the office or VPN without section 2.2 |
