# Clickwise

**Train your eye. Catch the phish.**

<p align="center">
  <img src="Mascot/click-wise-thumbnail-transparent.png" alt="Clickwise mascot holding a magnifying glass" width="220">
</p>

Clickwise is a Django security-awareness platform for practicing how to spot
phishing. Participants assess fictional emails, get immediate explanations, and
build points in their workspace league. Staff manage participants, teams, and
learning content.

## Features

- Practice rounds with server-selected scenarios and server-checked answers.
- Email Safety Labs with fictional inboxes, inert links, hints, red-flag
  explanations, and one-time scoring.
- Published learning paths and modules managed through Django admin.
- Workspace-scoped participant and team management, weekly and all-time league
  tables, and a staff dashboard.
- Responsive participant and staff interfaces with Django templates and HTMX.

## Requirements

- Python compatible with Django 6.1.3 (see `requirements.txt`).
- SQLite is the configured local-development database. Production database and
  shared cache configuration are deployment-specific.

## Local setup

Run these commands from the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DJANGO_DEBUG = "true"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. The root sends signed-out visitors to sign-up;
staff can use `/admin/` and the staff dashboard at `/dashboard/`. No demo users,
workspaces, or training content are inserted by migrations.

On macOS or Linux, activate the environment with `source .venv/bin/activate`
and set `DJANGO_DEBUG=true` in the shell before running Django commands.

## Optional training content

Email Safety Labs are distinct from scored practice-round scenarios. The
following command intentionally loads or refreshes the published built-in path,
module, and 60 fictional labs:

```powershell
python manage.py load_phishing_labs
```

The command is idempotent. Labs use fictional identities and reserved `.test`,
`.example`, or `.invalid` domains; simulated links cannot navigate.

Five practice-round scenarios can be loaded into an existing workspace with:

```powershell
python manage.py load_practice_scenarios <workspace-id>
```

Only use fictional training content and authorized audiences.

## Checks

```powershell
python manage.py check
python manage.py test
```

## Production configuration

Set `DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, a shared
`DJANGO_CACHE_URL` (Redis), and the required SMTP settings. Configure the TLS
terminating proxy to overwrite untrusted forwarding headers before enabling
HTTPS redirects and secure cookies. See [Project documentation](documentation.md)
and [Security policy](SECURITY.md) for configuration and security details.

## Project documents

- [Project documentation](documentation.md)
- [Progress log](progress.md)
- [Security policy](SECURITY.md)
