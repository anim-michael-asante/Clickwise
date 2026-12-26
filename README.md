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
- Tenant-scoped admin reports with KPI cards, local Chart.js visualizations,
  recent learner actions, leaderboards, at-risk summaries, and PDF export.
- Responsive participant and staff interfaces with Django templates and HTMX.
- Superuser maintenance controls for immediate or scheduled downtime, with
  participant notices, audit history, and in-app notifications.

## Requirements

- Python 3.13 (see the pinned dependencies in `requirements.txt`).
- SQLite is the configured local-development database. Production database and
  shared cache configuration are deployment-specific.

## Local setup

Run these commands from the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. The root sends signed-out visitors to sign-up;
staff can use `/admin/` and the staff dashboard at `/dashboard/`. No demo users,
workspaces, or training content are inserted by migrations.

On macOS or Linux, activate the environment with `source .venv/bin/activate`
and copy `.env.example` to `.env`. The example enables local debug settings and
contains no secret. Django generates a local development key when no key is
set. Never use that configuration in production.

## Maintenance operations

Platform superusers can open **Maintenance controls** from the dashboard or
visit `/maintenance/`. They can start maintenance immediately, schedule a
window, edit or cancel a scheduled window, and end an active window early.
Times use the configured Django site timezone (`TIME_ZONE`, UTC by default).
Participants see a notice in the portal and receive an HTTP 503 while a window
is active; superusers, Django admin, login/logout, health checks, and static
assets remain available. All changes are POST-only and audited. Lifecycle
notifications are generated as HTTP requests reconcile due windows, so they
may be delayed during periods with no site traffic; enforcement is calculated
from the configured timestamps. No email service or background worker is used.

Run `python manage.py migrate` after deploying to create maintenance records
and import an active legacy toggle before its model is removed.

## Optional training content

Email Safety Labs are distinct from scored practice-round scenarios. The
following command intentionally loads or refreshes the published built-in path,
module, and 30 fictional labs: 10 Easy, 10 Medium, and 10 Hard.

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

## Admin reports

Staff who are active admins for a workspace can open Reports from the staff
dashboard. Superusers can select a workspace. To create synthetic development
data, run:

```powershell
python manage.py seed_reports_demo
```

The command is available only with `DEBUG=true`; select **Clickwise Demo
Reports** in the Reports organization filter. The seed uses fictional users,
workspace-owned labs, and repeatable outcome data.

### Adding a report chart

Add a tenant-scoped aggregate service in `reports/services.py` that returns
`labels`, `datasets`, `has_data`, and a readable `summary`. Add a staff-only
JSON route in `reports/urls.py` and its view in `reports/views.py`, then add a
chart card to `reports/templates/reports/partials/dashboard_content.html`
using the shared `chart_body.html` partial. The card's `data-chart-type` must
match a supported type in `static/js/reports.js`; include axis titles, unit
formatting, and an accessible summary. Add focused service, tenant-scope, and
endpoint tests in `reports/tests.py`. Do not include names or other personal
data in chart responses.

## Checks

```powershell
python manage.py check
python manage.py test
```

GitHub Actions runs the Django test suite with SQLite on pull requests to
`main` and pushes to `main`. The same test command runs locally.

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

## License

All rights are reserved. This repository does not grant an open-source license
or permission to reuse, modify, or distribute its contents.
