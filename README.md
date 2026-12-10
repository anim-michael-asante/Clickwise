<div align="center">
  <img src="Mascot/click-wise-thumbnail-transparent.png" alt="Clickwise mascot" width="190">
  <h1>Clickwise</h1>
  <p><strong>Train your eye. Catch the phish.</strong></p>
  <p>A security-awareness app for practicing with fictional emails, learning the warning signs, and improving together.</p>
</div>

## What you can do

- **Practice:** Assess simulated emails and get instant feedback and scoring.
- **Learn:** Work through learning paths and sandboxed Email Safety Labs.
  Simulated links are inert; the answer key appears after you submit a verdict.
- **Manage:** Staff can manage workspaces, participants, and teams, and view
  all-time and weekly league tables.

## Run locally

Requires Python compatible with the Django version in `requirements.txt`.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DJANGO_DEBUG = "true"
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`. On macOS or Linux, activate with
`source .venv/bin/activate` and set `DJANGO_DEBUG=true` in your shell first.
You can also set it in a project-root `.env` file. No demo users, workspaces,
or training content are loaded automatically.

Run tests with `python manage.py test`.

<details>
<summary>Optional sample training content</summary>

Load or refresh the 60 fictional Email Safety Labs and their learning path:

```powershell
python manage.py load_phishing_labs
```

To load the five optional practice scenarios into an existing workspace:

```powershell
python manage.py load_practice_scenarios <workspace-id>
```

Both commands require an intentional run. Training emails must use fictional
addresses and reserved `.test`, `.example`, or `.invalid` domains.

</details>

<details>
<summary>Production configuration</summary>

Set `DJANGO_DEBUG=false` and configure `DJANGO_SECRET_KEY`,
`DJANGO_ALLOWED_HOSTS`, `DJANGO_CACHE_URL` (shared Redis), `DJANGO_EMAIL_HOST`,
and `DJANGO_DEFAULT_FROM_EMAIL` (verified sender). SMTP options are
`DJANGO_EMAIL_USER`, `DJANGO_EMAIL_PASSWORD`, `DJANGO_EMAIL_PORT`,
`DJANGO_EMAIL_USE_TLS`, and `DJANGO_EMAIL_USE_SSL`; TLS and SSL cannot both be
enabled.

`PHISHING_LAB_UNLOCK_THRESHOLD` defaults to 15 and accepts values from 1 to 20.
Sign-up attempts are limited to five per IP per hour using `REMOTE_ADDR`. A
reverse proxy must overwrite untrusted forwarding headers.

</details>

## More

[Project documentation](documentation.md) · [Security policy](SECURITY.md)
