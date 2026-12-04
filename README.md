# testarealm

A simple Django app that signs people in through our Keycloak, using [django-oidc-common](https://github.com/uk-gov-cyber/django-oidc-common). Once someone is signed in, it shows them a welcome page. That's all it does.

- **Its own Keycloak realm**, `testarealm`, made by the keycloak-sso repository. Like every realm there, it sends people on to `user-hub` to sign in.
- **Not on the portal.** People go straight to `https://testarealm.<Keycloak host>`.
- **Only people given access get in:** members of `/testarealm-client-users` in the realm. Anyone else who signs in sees "You don't have access".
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

The app's own code is one view and two templates.

HTTPS isn't optional, even for a test app. The sign-in callback carries a one-time code that's as good as a sign-in until it's used. Caddy makes HTTPS free.

## Pages

| Address | Who can see it | What it is |
|---|---|---|
| `/` | Signed in, with access | Welcome page, with **Sign out** |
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
- the public pages are public;
- signing out ends the Keycloak session;
- production settings refuse a missing secret key.

**Running it locally** works up to Keycloak's sign-in page, but no further. The client only accepts the deployed address as a redirect, by design. Test signing in on the server instead.

```sh
cp .env.example .env    # then: set -a; . ./.env; set +a
python manage.py migrate && python manage.py runserver
```

## Deploying

You need AWS credentials for the environment's account, and Terraform. The public Route 53 zone (`gcu.nonprod.security.gov.uk` or `gcu.service.security.gov.uk`) must be in that account. If it isn't, delegate `testarealm.<zone>` to a zone that is, and set `hosted_zone_name` to it.

The examples use `dev`. For production, use `prod` and `envs/prod.tfvars`.

**Workspaces:** Terraform's state is kept locally, one workspace per environment. Always set `TF_WORKSPACE`, as below, so you never apply one environment's settings to the other's server. It overrides `terraform workspace select`, and any `TF_WORKSPACE` your shell profile sets.

### First deploy

1. **Keycloak.** A Keycloak admin sets up the realm and client, as in [docs/keycloak-sso-changes.md](docs/keycloak-sso-changes.md), sections 1 and 2.
2. **The client secret.** The Keycloak admin puts it in the SSM parameter `/testarealm/dev/oidc-client-secret`, as in section 3.1 of that document.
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
6. **Give people access.** Follow section 3.2 of [docs/keycloak-sso-changes.md](docs/keycloak-sso-changes.md): they sign in once, then the Keycloak admin adds them to `/testarealm-client-users`.

If step 2 wasn't done before step 4, the app doesn't start. Put the secret in, then run `scripts/redeploy.sh dev`.

### Later deploys

Push to `main`, then:

```sh
scripts/redeploy.sh dev
```

This runs `/opt/testarealm/deploy.sh` on the server through SSM. That script fetches the code, rebuilds the image and replaces the app's container, then prints what happened. The app is down for a few seconds while its container is replaced.

### Changing the client secret

After it's regenerated in Keycloak, put the new one in the SSM parameter (section 3.1 of the Keycloak document), and run `scripts/redeploy.sh dev`.

### Looking at the server

There's no SSH. Use Session Manager, from the AWS console (**EC2 → the instance → Connect → Session Manager**) or the command line:

```sh
aws ssm start-session --target "$(TF_WORKSPACE=dev terraform -chdir=terraform output -raw instance_id)"
sudo docker logs app      # the app; refused sign-ins are logged with the reason
sudo docker logs caddy    # HTTPS and the certificate
sudo cat /var/log/cloud-init-output.log   # the first start
```

### Removing it

```sh
cd terraform && TF_WORKSPACE=dev terraform destroy -var-file=envs/dev.tfvars
```

Then delete the SSM parameter, and ask the Keycloak admin to remove the realm.

## What's in AWS

| Part | Details |
|---|---|
| Network | The existing default VPC (`vpc_id`), in one of its default public subnets. Terraform only reads it |
| Server | EC2 `t3.small` running Amazon Linux 2023, with an encrypted disk and IMDSv2 only. It has a fixed public address (Elastic IP) and the DNS name `testarealm.<zone>` |
| Firewall | 443 and 80 in from anywhere (80 is for Let's Encrypt, and redirects to HTTPS). Nothing else in: no SSH |
| Containers | **Caddy**: HTTPS, certificate renewal, and the redirect from HTTP. **App**: gunicorn and Django, running as a non-root user on a read-only filesystem. Both restart by themselves, including after a reboot |
| Data | SQLite on a Docker volume. It holds only sessions and a copy of each person's name and email from Keycloak |
| Secrets | The client secret is in SSM Parameter Store, encrypted. The server can read that one parameter and nothing else. Django's key is generated on the server. Neither is in Terraform's state or in git |
| Access | Session Manager, through the instance's role |

**Rough cost:** about $20 a month: the instance about $17, plus the public address and disk.

## Things to know

- **Changes in Keycloak reach people at their next sign-in.** Adding someone to `/testarealm-client-users`, or removing them, doesn't affect a session they already have.
- **A new server is a fresh start.** Changing `user_data.sh.tftpl`, or anything it uses, replaces the server. People are signed out, and Caddy gets a new certificate. Nothing else is lost: everyone's account is in Keycloak.
- **Let's Encrypt limits certificates** to 5 a week for the same name. Rebuilding the server many times in a day can hit that, and HTTPS then fails until the limit resets.
- **One server, no redundancy.** If it stops, the app is down until it's restarted. That's fine for a test app.
- **django-oidc-common is pinned to `v0.3.0`**, which has everything sign-in needs. Bump it deliberately, and read its CHANGELOG first.
