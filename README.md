# testarealm

A simple Django app that signs people in through our Keycloak, using [django-oidc-common](https://github.com/uk-gov-cyber/django-oidc-common). Once someone is signed in, it shows them a welcome page. The app's admins also get a People page, where they invite and remove the app's users.

It's the worked example in keycloak-sso's guide, **Adding a standalone app and realm to Keycloak**: every name and address in that guide is this app's.

- **Its own Keycloak realm**, `testarealm`, made by the keycloak-sso repository. Like every realm there, it sends people on to `user-hub` to sign in.
- **Not on the portal.** People go straight to the app's address, the Terraform output `app_url` (now `https://testarealm.isitdevops.com`).
- **Only people given access get in:** members of `/testarealm-client-users` in the realm. Anyone else who signs in sees "You don't have access".
- **Its admins manage who has access**, in the app: members of `/testarealm-client-admins` invite people by email, and remove them. The app does this through Keycloak's Admin API with `oidc_common.users`, using two service accounts that can only reach its own groups. A Keycloak administrator chooses the admins.
- **Runs on one EC2 instance** with a fixed public address, built by Terraform. It runs two containers: Caddy, which handles HTTPS with a free Let's Encrypt certificate, and the app.

## What's where

| Path | What |
|---|---|
| `app/` | The Django app, its tests and its Dockerfile |
| `terraform/` | The server, its address and its DNS name |
| `terraform/user_data.sh.tftpl` | What the server runs at first start, including `/opt/testarealm/deploy.sh` |
| `scripts/redeploy.sh` | Deploys the latest pushed code to the server |
| [docs/keycloak-sso-changes.md](docs/keycloak-sso-changes.md) | **What a Keycloak admin must do in keycloak-sso first** |

## How signing in works

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as testarealm
    participant R as Keycloak: testarealm realm
    participant H as Keycloak: user-hub
    B->>A: GET /
    A-->>B: Not signed in: go to /oidc/authenticate/
    B->>R: Sign-in request (with PKCE)
    R-->>B: Go to user-hub
    B->>H: Email and password
    H-->>B: Back to the testarealm realm
    B->>A: /oidc/callback/?code=…
    A->>R: Swap the code for tokens (with the client secret)
    A->>A: Token has testarealm-client/access? Signed in : "No access"
    A-->>B: Welcome page
```

`app/testarealm/settings.py` points django-oidc-common at the realm. The package does the rest:

- the sign-in redirect and its callback;
- the check for the `access` role;
- matching people by their Keycloak ID;
- signing out of both the app and Keycloak;
- Keycloak's back-channel logout notices.

For the People page, `oidc_common.users` does the Keycloak side of inviting and removing. The app's own code (`app/testarealm/views.py`) decides who may do it, and which addresses may be invited. It also ends a removed person's sessions at once, and logs who did what. It follows the package's guide, **Adding standalone app accounts to Keycloak**, step by step.

### Inviting and removing

| | What happens |
|---|---|
| **Who may** | People with `testarealm-client/admin`, which `/testarealm-client-admins` gives. Recorded as `is_staff` at each sign-in (`app/testarealm/auth.py`) |
| **Who may be invited** | Addresses at `INVITE_EMAIL_DOMAINS` or their subdomains. The Terraform variable `invite_email_domains` sets it; it defaults to `gov.uk` |
| **Invite someone new** | They get a `user-hub` sign-in and Keycloak's email to verify their address and set a password. Then they can sign in |
| **Invite someone with a sign-in** | They can sign in straight away. No email: tell them yourself |
| **Remove someone** | Their access goes and their `testarealm` account is deleted. Their sessions in the app end at once. Their `user-hub` sign-in is kept, as other apps may use it |
| **Admins** | Can't be removed on the page. A Keycloak administrator adds and removes admins |
| **Records** | Every invite and removal, with who did it and the outcome, goes to the log as `testarealm.audit` |

HTTPS isn't optional, even for a test app. The sign-in callback carries a one-time code that's as good as a sign-in until it's used. Caddy makes HTTPS free.

## Pages

| Address | Who can see it | What it is |
|---|---|---|
| `/` | Signed in, with access | Welcome page, with **Sign out**, and for admins **Manage who can use it** |
| `/people/` | The app's admins | Who has access, **Remove** buttons, and the invite form |
| `/people/invite/`, `/people/<id>/remove/` | The app's admins | The form and buttons post here |
| `/no-access/` | Anyone | Where a refused sign-in lands |
| `/logged-out/` | Anyone | After signing out (from the package) |
| `/oidc/authenticate/`, `/oidc/callback/` | | Sign-in (from the package) |
| `/logout/` | | Sign out: a POST, with a confirm page on GET (from the package) |
| `/oidc/backchannel-logout/` | Keycloak | Keycloak ending a session (from the package) |

## Develop and test

```sh
cd app
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest
ruff check . && ruff format --check .
```

The tests never call Keycloak. They check that:

- sign-in goes to the right realm, with PKCE;
- the welcome page needs sign-in, and greets the person;
- the People page and its actions are refused to everyone but admins, and only accept POSTs to change anything;
- the `admin` role sets `is_staff` at sign-in, and losing it clears it;
- invites only go to the allowed domains, and each outcome and error shows the right message, without Keycloak's details;
- removing someone ends their sessions and stops their Django user;
- the public pages are public;
- signing out ends the Keycloak session;
- production settings refuse a missing secret key.

**Running it locally** works up to Keycloak's sign-in page, but no further. The client only accepts the deployed address as a redirect, by design. The People page can't work locally either: Keycloak's Admin API only accepts calls from the server's address. Test both on the server.

```sh
cp .env.example .env    # then: set -a; . ./.env; set +a
python manage.py migrate && python manage.py runserver
```

## Deploying

You need AWS credentials for the environment's account, and Terraform. The public Route 53 zone (`gcu.nonprod.security.gov.uk` or `gcu.service.security.gov.uk`) must be in that account. If it isn't, delegate `testarealm.<zone>` to a zone that is, and set `hosted_zone_name` to it.

The examples use `dev`. For production, use `prod` and `envs/prod.tfvars`.

**Workspaces:** Terraform's state is kept locally, one workspace per environment. Always set `TF_WORKSPACE`, as below, so you never apply one environment's settings to the other's server. It overrides `terraform workspace select`, and any `TF_WORKSPACE` your shell profile sets.

### First deploy

1. **Keycloak.** A Keycloak admin follows keycloak-sso's guide, as [docs/keycloak-sso-changes.md](docs/keycloak-sso-changes.md) describes, sections 1 and 2. Section 2.1 needs the server's address, so on a first deploy do step 4 first and give them `terraform output -raw public_ip`. Until then, sign-in works but the People page shows "Couldn't get the list of people".
2. **The two client secrets.** The Keycloak admin puts them in the SSM parameters `/testarealm/dev/oidc-client-secret` and `/testarealm/dev/oidc-hub-client-secret`, as in the guide's section 3.1.
3. **Push this repository to GitHub.** The server builds from `main` on GitHub, not from your copy.
4. **Build the server:**

   ```sh
   cd terraform
   export TF_WORKSPACE=dev
   terraform init
   terraform apply -var-file=envs/dev.tfvars
   ```

   This uses the existing default VPC and creates the security group, the server with its fixed address, and the DNS name `testarealm.gcu.nonprod.security.gov.uk`.

   The server then needs about five minutes to install Docker, fetch the code, build the image and start the containers. Caddy gets its certificate once the DNS name resolves, usually within a minute or two after that.
5. **Check it:** open `terraform output -raw app_url`. You're sent to sign in.
6. **The first admin.** The Keycloak admin makes them one, as in the guide's section 3.2. They then invite everyone else on the People page.

If step 2 wasn't done before step 4, the app doesn't start. Put the secrets in, then run `scripts/redeploy.sh dev`.

### Adding invites to a server built before them

Servers built before the People page don't have its settings, or permission to read the hub secret. Once the Keycloak admin has done the guide, including both secrets in SSM, push to `main` and apply again, with the same workspace and settings the server was built with:

```sh
cd terraform
TF_WORKSPACE=<its workspace> terraform apply [-var-file=envs/<env>.tfvars]
```

The plan **replaces the server**, because its start-up script changed. It **keeps the Elastic IP**, so the address in keycloak-sso's `admin_api_cidrs.py` stays right. The plan should also update the IAM policy, and add the output `hub_client_secret_parameter`. Everyone is signed out, and Caddy gets a new certificate.

### Later deploys

Push to `main`, then:

```sh
scripts/redeploy.sh dev
```

This runs `/opt/testarealm/deploy.sh` on the server through SSM. That script fetches the code, rebuilds the image and replaces the app's container, then prints what happened. The app is down for a few seconds while its container is replaced.

### Changing a client secret

After either is regenerated in Keycloak, put the new one in its SSM parameter (the guide's section 3.1), and run `scripts/redeploy.sh dev`.

### Looking at the server

There's no SSH. Use Session Manager, from the AWS console (**EC2 → the instance → Connect → Session Manager**) or the command line:

```sh
aws ssm start-session --target "$(TF_WORKSPACE=dev terraform -chdir=terraform output -raw instance_id)"
sudo docker logs app      # the app: refused sign-ins with the reason, and testarealm.audit
sudo docker logs caddy    # HTTPS and the certificate
sudo cat /var/log/cloud-init-output.log   # the first start
```

### Removing it

```sh
cd terraform && TF_WORKSPACE=dev terraform destroy -var-file=envs/dev.tfvars
```

This releases the Elastic IP. Then delete the two SSM parameters, and ask the Keycloak admin to remove the realm, the hub client and the `admin_api_cidrs.py` entries.

## What's in AWS

| Part | Details |
|---|---|
| Network | The existing default VPC (`vpc_id`), in one of its default public subnets. Terraform only reads it |
| Server | EC2 `t3.small` running Amazon Linux 2023, with an encrypted disk and IMDSv2 only. It has a fixed public address (Elastic IP) and the DNS name `testarealm.<zone>`. Its calls to Keycloak's Admin API come from that address |
| Firewall | 443 and 80 in from anywhere (80 is for Let's Encrypt, and redirects to HTTPS). Nothing else in: no SSH |
| Containers | **Caddy**: HTTPS, certificate renewal, and the redirect from HTTP. **App**: gunicorn and Django, running as a non-root user on a read-only filesystem. Both restart by themselves, including after a reboot |
| Data | SQLite on a Docker volume. It holds only sessions and a copy of each person's name and email from Keycloak |
| Secrets | The two client secrets are in SSM Parameter Store, encrypted. The server can read those two parameters and nothing else. Django's key is generated on the server. None is in Terraform's state or in git |
| Access | Session Manager, through the instance's role |

**Rough cost:** about $20 a month: the instance about $17, plus the public address and disk.

## Things to know

- **Changes in Keycloak reach people at their next sign-in.** That includes being made an admin or no longer being one. Removing someone on the People page is the exception: the app ends their sessions itself. Removing them in the Keycloak console doesn't.
- **The hub secret matters most.** With it, someone could read every `user-hub` sign-in's name and email, and delete or take over the sign-ins this app created. Keep it in SSM only.
- **Removed people's `user-hub` sign-ins stay**, in `/testarealm-client-managed`, until they're tidied up centrally.
- **A new server is a fresh start.** Changing `user_data.sh.tftpl`, or anything it uses, replaces the server. People are signed out, and Caddy gets a new certificate. Nothing else is lost: everyone's account is in Keycloak.
- **Let's Encrypt limits certificates** to 5 a week for the same name. Rebuilding the server many times in a day can hit that, and HTTPS then fails until the limit resets.
- **One server, no redundancy.** If it stops, the app is down until it's restarted. That's fine for a test app.
- **The Elastic IP is the app's key to the Admin API.** If it's ever released (`terraform destroy`), invites fail with "Request blocked" until keycloak-sso's `admin_api_cidrs.py` has the new address.
- **django-oidc-common is pinned to `v0.4.0`**, the first with `oidc_common.users`. Bump it deliberately, and read its CHANGELOG first.
