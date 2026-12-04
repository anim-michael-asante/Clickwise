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
