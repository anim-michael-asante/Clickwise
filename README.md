# Clickwise
Clickwise is a Django security-awareness platform that trains people to spot phishing. Users judge simulated emails, learn the red flags from instant feedback, and compete on a private league table. Admins get a dashboard to track progress and manage scenarios.

## Environment configuration

Set `DJANGO_DEBUG=true` only for local development. Production must set
`DJANGO_DEBUG=false`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`,
`DJANGO_CACHE_URL` (a shared Redis URL), `DJANGO_EMAIL_HOST`, and
`DJANGO_DEFAULT_FROM_EMAIL` (a verified sender). SMTP can be
configured with `DJANGO_EMAIL_PORT`, `DJANGO_EMAIL_USER`,
`DJANGO_EMAIL_PASSWORD`, `DJANGO_EMAIL_USE_TLS`, `DJANGO_EMAIL_USE_SSL`, and
`DJANGO_DEFAULT_FROM_EMAIL`. Signup attempts are limited to five per IP per
hour; the IP is read from `REMOTE_ADDR`, so any reverse proxy must overwrite
untrusted forwarding headers.

## Email Safety Labs

Email Safety Labs are separate from scored practice-round Scenarios. Lab emails
are sanitized and shown in a sandboxed inbox; simulated links are inert and can
only reveal their fictional destination. The answer key is sent only after a
participant submits a verdict. A user earns points for a lab only once; retries
remain available for practice. Published global labs are visible to all players,
while organization-specific labs and hide settings are scoped to their workspace.

Apply the learning-library migration before using Labs:

```powershell
python manage.py migrate learn
```

The fixture contains 60 fictional labs (20 per difficulty, including five
legitimate messages at each level). It is not loaded automatically. To seed or
refresh the built-in path and lab set intentionally, run:

```powershell
python manage.py load_phishing_labs
```

The command is idempotent. Built-in labs are read-only in the admin. Admins can
create global labs, attach them to a published module, assign them as ordered
steps in a learning path, preview the sanitized inbox and private answer key,
duplicate a lab as a draft, and import/export JSON from the Email Labs admin.
Scored completions and missed red flags are available through the read-only
attempt and flag-outcome admin lists. The dashboard shows workspace lab
completions and earned points.

Medium labs unlock after `PHISHING_LAB_UNLOCK_THRESHOLD` scored Easy labs;
Hard labs unlock after the same number of scored Medium labs. The setting
defaults to 15 and accepts values from 1 to 20. All domains used in lab email
addresses and URLs must end in the reserved `.test`, `.example`, or `.invalid`
suffixes. Do not add real organization domains or clickable links.
