# Clickwise

![Clickwise mascot](Mascot/click-wise-thumbnail.webp)

Clickwise is a Django security-awareness platform for practicing how to spot
phishing. Participants review fictional emails, get feedback, and build points
in workspace leagues. Staff can manage workspaces, participants, and teams.

## What's included

- **Practice rounds:** Participants assess simulated emails and receive
  server-checked results and scoring.
- **Email Safety Labs:** A sandboxed inbox with immediate feedback, red-flag
  explanations, and simulated links that cannot navigate to real websites.
- **Learning paths:** Published paths and modules organize learning content
  and Labs.
- **Workspace management:** Staff dashboards, participant and team
  management, and all-time and weekly league tables.
- **Account security:** Django authentication, sign-up protections, and
  security-focused defaults.

## Get started

You'll need Python compatible with the Django version in `requirements.txt`.

From the repository root, create and activate a virtual environment, install
dependencies, and enable Django’s local development settings:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DJANGO_DEBUG = "true"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

On macOS or Linux, activate the environment with
`source .venv/bin/activate` and set `DJANGO_DEBUG=true` in your shell before
running the Django commands. Alternatively, put `DJANGO_DEBUG=true` in a
project-root `.env` file; the app loads it without overriding shell variables.

Open `http://127.0.0.1:8000/` to sign in or create an account. The Django admin
is at `/admin/`. No sample users, workspaces, or training content are loaded
automatically.

Run the test suite with:

```powershell
python manage.py test
```

## Optional training content

Email Safety Labs are distinct from scored practice-round scenarios. To load
or refresh the built-in learning path and 60 fictional Labs, run:

```powershell
python manage.py load_phishing_labs
```

This command is idempotent and only runs when explicitly requested. Labs use
fictional sender and recipient addresses and reserved `.test`, `.example`, or
`.invalid` domains. Simulated links are inert, and the answer key is shown only
after a participant submits a verdict.

To load the five optional practice scenarios into an existing workspace, run:

```powershell
python manage.py load_practice_scenarios <workspace-id>
```

Replace `<workspace-id>` with the workspace's database ID. Do not use real
organization domains or clickable links in training content.

## Configuration

For local development, set `DJANGO_DEBUG=true`. A development secret key is
generated automatically when `DJANGO_SECRET_KEY` is not set.

Before deploying, configure:

- `DJANGO_DEBUG=false`
- `DJANGO_SECRET_KEY`
- `DJANGO_ALLOWED_HOSTS` (comma-separated hostnames)
- `DJANGO_CACHE_URL` (a shared Redis URL)
- `DJANGO_EMAIL_HOST` and `DJANGO_DEFAULT_FROM_EMAIL` (a verified sender)

SMTP credentials and options can also be set with `DJANGO_EMAIL_USER`,
`DJANGO_EMAIL_PASSWORD`, `DJANGO_EMAIL_PORT`, `DJANGO_EMAIL_USE_TLS`, and
`DJANGO_EMAIL_USE_SSL`. TLS and SSL must not both be enabled.

Email Safety Lab difficulty unlocks use
`PHISHING_LAB_UNLOCK_THRESHOLD`, which defaults to 15 and accepts values from
1 to 20. Production sign-up attempts are limited to five per IP per hour. If
the app runs behind a reverse proxy, configure it to overwrite untrusted
forwarding headers; the rate limit uses `REMOTE_ADDR`.

## Documentation

- [Project documentation](documentation.md)
- [Security policy](SECURITY.md)
