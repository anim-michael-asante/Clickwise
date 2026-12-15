# Clickwise Security Audit Report

Audit date: 2026-12-15

## Executive summary

The audit reviewed the Django routes and views, forms, authentication and password reset flows, tenant authorization, admin tools, lab content sanitization, report exports, management commands, settings, browser code, and declared dependencies.

The confirmed actionable finding was Django 6.1.3, which `pip-audit` reported as affected by seven Django security advisories. The dependency pin now requests Django 6.1.4. A second audit of the updated requirement reported no known vulnerabilities in the direct pinned requirements. The local environment still has Django 6.1.3 because pip stalled while downloading the replacement wheel, so the patched runtime has not been verified here.

No directly exploitable authorization, injection, XSS, CSRF, upload, redirect, or business-logic flaw was confirmed in the inspected application code. This is not a claim that all vulnerabilities are fixed: some requested scanners and the patched runtime could not be verified in this environment.

## Attack surface reviewed

- **Routes and views:** account home, signup, login, logout, password reset, tour progress; participant practice and team joining; staff workspace, participant and team administration; learning paths and email labs; staff reports, JSON chart responses, CSV/PDF exports, and reminder endpoint.
- **Forms and APIs:** Django forms and model forms; JSON chart responses. No separate API framework was found.
- **Authentication and admin:** Django authentication and password reset, django-axes login lockout, Django admin, and custom lab import/preview views.
- **Uploads and content:** no participant upload route was found. The staff-only email-lab JSON importer limits input to 2 MB and 100 labs. Lab HTML is sanitized before it is rendered in a sandboxed iframe.
- **Integrations and background work:** SMTP, Redis cache, disposable-email validation, and management commands for fixtures/demo data. No task queue or external HTTP integration was found in the reviewed source.
- **Settings and secrets:** environment-driven production settings, local ignored `.env`, SQLite database configuration, password hashers, security headers, and CSP.

## Findings

### F-01 — Vulnerable Django dependency

**Before:** `requirements.txt` pinned Django 6.1.3. `pip-audit` identified these advisories, all fixed in Django 6.1.4 for this release series:

| Advisory | CVSS v3.1 | CWE | OWASP | Before / after | Application relevance |
|---|---|---|---|---|---|
| CVE-2026-132092 — SQL injection in `range`/`in` lookups | 9.8 Critical — `AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` | CWE-89 | A03:2021 Injection; A06:2021 Vulnerable and Outdated Components | Before: Django 6.1.3 vulnerable. After: requirement is 6.1.4; installed runtime pending. | Exploitation requires vulnerable lookup construction involving percent signs in aliases or key transforms. No user-controlled dynamic lookup construction was found in the inspected code. |
| CVE-2026-124827 — attacker-controlled file write through GeoDjango `RasterField` | 8.8 High — `AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` | CWE-73 | A06:2021 Vulnerable and Outdated Components | Before: Django 6.1.3 vulnerable. After: requirement is 6.1.4; installed runtime pending. | No GeoDjango app, `RasterField`, or GIS form/admin usage was found. |
| CVE-2026-115868 — XSS in `truncatechars_html` | 6.1 Medium — `AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N` | CWE-79 | A03:2021 Injection; A06:2021 Vulnerable and Outdated Components | Before: Django 6.1.3 vulnerable. After: requirement is 6.1.4; installed runtime pending. | No use of `truncatechars_html` or `Truncator.chars(html=True)` was found. |
| CVE-2026-132809 — GeoDjango `OGRGeometry.wkb` buffer overflow | 5.3 Medium — `AV:N/AC:L/PR:N/UI:N/S:U/C:N/I:N/A:L` | CWE-131 | A06:2021 Vulnerable and Outdated Components | Before: Django 6.1.3 vulnerable. After: requirement is 6.1.4; installed runtime pending. | No GeoDjango usage was found. |
| CVE-2026-125673 — cache poisoning involving dot segments | 3.7 Low — `AV:N/AC:H/PR:N/UI:N/S:U/C:N/I:L/A:N` | CWE-41 | A06:2021 Vulnerable and Outdated Components | Before: Django 6.1.3 vulnerable. After: requirement is 6.1.4; installed runtime pending. | Django cache middleware and `cache_page()` were not found in use. |
| CVE-2026-119642 — admin changelist information leakage through a `OneToOneField` primary key alias | 2.7 Low — `AV:N/AC:L/PR:H/UI:N/S:U/C:L/I:N/A:N` | CWE-200 | A01:2021 Broken Access Control; A06:2021 Vulnerable and Outdated Components | Before: Django 6.1.3 vulnerable. After: requirement is 6.1.4; installed runtime pending. | Models have ordinary `OneToOneField` relationships, but no custom `OneToOneField` primary key was found in the reviewed app models. |
| CVE-2026-127929 — admin changelist information leakage through reverse relations | 2.7 Low — `AV:N/AC:L/PR:H/UI:N/S:U/C:L/I:N/A:N` | CWE-200 | A01:2021 Broken Access Control; A06:2021 Vulnerable and Outdated Components | Before: Django 6.1.3 vulnerable. After: requirement is 6.1.4; installed runtime pending. | The vulnerable behavior requires staff view permission and known relation names. Upgrade removes the framework exposure. |

**Exploit scenario:** an attacker may target any reachable application path that invokes an affected Django code path. Application-level reachability was not established for the conditional framework flaws above; the installed framework version was nevertheless vulnerable and should be patched.

**Remediation:** `requirements.txt` now pins Django 6.1.4. This is a patch release and requires no project schema changes. The post-change direct requirement audit reports no known vulnerabilities.

**Status:** Source dependency declaration fixed. Patched local runtime and full dependency tree remain unverified because the Django wheel download and installed-environment audit did not complete.

## Configuration and other review notes

- `manage.py check --deploy` with production-like settings and the local configured secret reported `security.W005` (HSTS does not include subdomains) and `security.W021` (HSTS preload is disabled). `SECURE_HSTS_SECONDS`, HTTPS redirect, secure session/CSRF cookies, CSP, clickjacking protection, content-type sniffing protection, and referrer policy are configured for non-debug deployments.
- HSTS subdomain inclusion/preload was not enabled. Enabling it can affect every subdomain and requires confirmation that all subdomains are HTTPS-only. The deployment domain and subdomain inventory were not provided.
- The local ignored `.env` sets `DEBUG=True`, which produced expected development warnings in `check --deploy`. It is not tracked by Git. Production settings require `DJANGO_DEBUG=false`, an explicit secret, allowed hosts, Redis, and SMTP configuration.
- The local secret value was not printed or copied. A gitleaks/trufflehog scan was unavailable, so absence of secrets across all Git history is unverified.
- Rate limiting was found on signup, password reset, tour updates, and lab submissions. Login lockout is configured through django-axes.
- Object access checks were found on participant updates/deletes, report activity details, and lab results. Tenant-scoped organization and team queries were also reviewed.

## Changes made

- `security: upgrade Django to 6.1.4` — update the pinned framework release to include fixes for the seven advisories above.
- `security: document audit findings and verification limits` — add this report so the result and remaining verification steps are reviewable.

## Verification

- Full application test suite: **116 tests passed**. The environment still used Django 6.1.3 during this run.
- `pip-audit -r requirements.txt --disable-pip --no-deps` after the pin update: **no known vulnerabilities found** among the direct pinned requirements. `--no-deps` means the transitive dependency tree was not included.
- `manage.py check --deploy` with production-like environment values: two warnings, `W005` and `W021`, described above. The actual configured local secret passed the weak-key check.
- `manage.py check --deploy` under the local `.env`: five warnings, including `DEBUG=True`, expected for the local development configuration.
- Bandit: run did not complete in the available environment; no scan result is claimed.
- Semgrep: could not initialize its Windows certificate store; no scan result is claimed.
- Gitleaks/trufflehog: neither tool was available; no full secret-history scan is claimed.
- A patched Django wheel install stalled while downloading, including on retry. The installed runtime remains 6.1.3. The post-update `pip-audit` checked the requirements declaration, not the installed environment.

## Residual risks and follow-ups

1. Install the pinned Django 6.1.4 in CI/deployment, run the full test suite there, and verify `django.get_version()` reports 6.1.4.
2. Run a transitive dependency audit after the environment is able to resolve/install all requirements.
3. Run Bandit, Semgrep, and gitleaks or trufflehog in a compatible CI runner; inspect and triage their findings.
4. Confirm whether every subdomain is HTTPS-only before setting `SECURE_HSTS_INCLUDE_SUBDOMAINS=True`. Consider preload only after reviewing all domain behavior and preload requirements.
5. Add continuous dependency advisory checks, secret scanning in CI and Git history, and periodic penetration testing of tenant boundaries and account recovery.
6. Confirm the production reverse proxy replaces untrusted forwarded headers and that `DJANGO_DEBUG=false` is enforced in the deployed environment.
