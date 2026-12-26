# Clickwise Security Review

**Review date:** 2026-12-26  
**Disposition:** Read-only source review; no application code or data was modified. No network targets or email services were contacted.

## Scope and confirmed stack

Reviewed the Django settings and URL configuration, application models/forms/views/admin registrations, migrations, templates, JavaScript and HTMX behavior, report and maintenance services, requirements, documentation, and repository layout. The checked-out code is the authority for the following stack:

- Python with Django 6.1.4 pinned in `requirements.txt` (project docs mention 6.1.3).
- Django templates and HTMX, with local JavaScript and Chart.js assets.
- SQLite configured in `config/settings.py`; PostgreSQL is not configured in this checkout.
- Local-memory cache in debug mode; Django Redis cache backend configured for non-debug mode.
- Django authentication, Argon2-first password hashing, `django-axes`, server-side sessions, and Django CSRF middleware.
- SMTP password-reset backend only when debug is disabled; console email backend in debug mode.
- Celery is not installed or configured, and there are no task modules or broker settings. No real simulation sending or reminder sending path was found; the report reminder endpoint currently returns an unavailable response.
- No Docker, Compose, or other deployment manifest was found in the repository root.

## Roles, trust boundaries, and entry points

- **Participant:** authenticated non-staff user. Can use practice rounds, learning labs, team join codes, own results, and own onboarding state.
- **Workspace admin:** Django `is_staff` user with an active `OrganizationMembership` having role `admin`. Dashboard, participant/team management, and reports select an organization from that membership. Organization-specific object lookups were reviewed for scope.
- **Platform admin:** Django superuser. Can access cross-organization report selection and unassigned-user management, plus maintenance controls. Django admin remains protected by Django model permissions.
- **Anonymous visitor:** signup, login, password reset, health check, and static resources.

Main HTTP entry points are declared in `config/urls.py`, `game/urls.py`, `learn/urls.py`, `reports/urls.py`, and `maintenance/urls.py`. Mutations use POST and standard CSRF middleware; HTMX requests use the same server views and include CSRF tokens in the reviewed forms. Admin import accepts JSON through Django admin. No general-purpose file uploads, raw SQL, `mark_safe`, or `csrf_exempt` usage was found in the reviewed application Python/templates.

## Findings

### 1. CSV export does not neutralize spreadsheet formulas

- **Status:** Confirmed
- **Remediation:** Implemented in `reports/views.py`; all CSV rows now pass string cells through formula neutralization. Not runtime-tested.
- **Severity:** Medium — CVSS 3.1 **4.2** (`AV:N/AC:L/PR:L/UI:R/S:U/C:L/I:L/A:N`)
- **CWE:** CWE-1236 — Improper Neutralization of Formula Elements in a CSV File
- **OWASP:** A03:2021 Injection
- **Location:** `reports/views.py:538` and `reports/views.py:548` (CSV row emission); source values are built in `reports/services.py:911` and report context.
- **Evidence:** The authenticated CSV export passes names, training-item titles, actions, and at-risk reasons directly to `csv.writer`. CSV quoting protects delimiters but does not prevent spreadsheet software from evaluating cells beginning with `=`, `+`, `-`, or `@` as formulas. User-controlled names and admin-managed training titles can reach these cells.
- **Local reproduction:** With dummy data, set a participant first or last name or a training item title to a value beginning with `=HYPERLINK(...)`, then export the authorized tenant CSV and open it in a spreadsheet application. No external URL needs to be contacted to verify that the exported cell begins with a formula marker.
- **Impact:** A report viewer can be exposed to spreadsheet formula execution when opening an exported report. Depending on the spreadsheet application and formula, this can expose data or cause unintended actions.
- **Suggested fix:** Escape or prefix formula-leading text values in every user-controlled CSV cell (including leading whitespace/control characters before a formula marker). Add regression tests for `=`, `+`, `-`, and `@` values from names and titles, and verify numeric/date columns remain numeric.

### 2. Revisiting a completed lab creates unlimited extra attempt rows

- **Status:** Confirmed
- **Remediation:** Implemented in `learn/views.py`; new attempts are limited to 12 per user/lab per 24-hour cache window, and over-limit revisits return the previous result. Not runtime-tested.
- **Severity:** Medium — CVSS 3.1 **4.3** (`AV:N/AC:L/PR:L/UI:N/S:U/C:N/I:N/A:L`)
- **CWE:** CWE-400 — Uncontrolled Resource Consumption
- **OWASP:** A04:2021 Insecure Design
- **Location:** `learn/views.py:291-301`
- **Evidence:** `lab_detail` creates an `IN_PROGRESS` `LabAttempt` when no active attempt exists. After the participant completes a lab, returning to its detail page creates a new attempt. The model only constrains one active attempt and one scored attempt per user/lab; completed unscored retry rows are not bounded.
- **Local reproduction:** Using a dummy participant and lab, complete the lab once, then repeatedly GET the same lab detail route. Confirm each visit creates another unscored in-progress attempt in the local database. No external requests are needed.
- **Impact:** An authenticated participant can grow the attempts table and associated reporting workload by repeatedly reopening a completed lab, potentially degrading database availability.
- **Suggested fix:** Reuse an existing completed attempt for review, or explicitly cap/expire unscored retries and clean them up. Add a regression test asserting repeated detail GETs do not create unbounded attempt rows.

### 3. Signup reveals whether a username is already registered

- **Status:** Confirmed
- **Remediation:** Implemented in `accounts/views.py` and `templates/auth/signup.html`; accepted and username-collision submissions now receive the same redirect and message, and new accounts require a subsequent login. Not runtime-tested.
- **Severity:** Low — CVSS 3.1 **4.3** (`AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N`)
- **CWE:** CWE-204 — Observable Response Discrepancy
- **OWASP:** A07:2021 Identification and Authentication Failures
- **Location:** `accounts/forms.py:72-79`; duplicate race handling at `accounts/views.py:84-89`
- **Evidence:** Signup validation checks the user table and returns “That username is already taken.” for existing names, while available names proceed. The public endpoint therefore serves as a username enumeration oracle. Password-reset responses are normalized and IP rate-limited; login attempts use `django-axes`.
- **Local reproduction:** Submit the signup form twice with the same dummy username and compare its validation response with a fresh username.
- **Impact:** An unauthenticated party can confirm account names, which can aid targeted credential attacks and user profiling.
- **Suggested fix:** Use an enrollment/invitation flow or otherwise avoid confirming account existence in public signup responses. Add a regression test ensuring duplicate and available-name responses do not disclose account state if public signup remains enabled.

## Control review notes

- **Tenant isolation:** Reviewed participant CRUD, team editing, report scope, report detail IDs, and player queries. Organization admin operations bind target objects to the caller’s active admin organization; report organization selection is available only to superusers. No cross-tenant object-ID bypass was confirmed in those paths.
- **Access control:** Staff dashboard entry uses `is_staff`; organization operations additionally require active admin membership. Report endpoints require staff plus report scope. Maintenance control is superuser-only. Django admin model permissions still apply.
- **Authentication:** Password reset uses Django’s single-use token flow and generic completion behavior. Signup and password-reset requests are rate-limited by client address; login lockout is configured with django-axes. No invite workflow is implemented.
- **Injection/XSS:** Django template autoescaping is in use. Simulated lab HTML passes through a custom allow-list sanitizer that strips attributes and active tags before rendering inside a sandboxed iframe. I found no unescaped dynamic template output or raw SQL usage in the reviewed code.
- **CSRF/redirect/clickjacking:** CSRF middleware is enabled, mutating routes reviewed are POST-only, logout is POST-only, and no `csrf_exempt` was found. Login redirects use Django’s standard validation. Frame denial and CSP frame-ancestors are configured.
- **Game integrity:** Scenario answers and points are computed server-side; active rounds are tied to the signed-in user’s membership and scenario assignments. Unique constraints protect scenario attempts and scored lab attempts. Correct answers are not included in the initial practice/lab render. The lab retry-row growth is tracked above.
- **Simulation abuse:** Built-in lab addresses and links are restricted to reserved fictional domains; the lab iframe has no script permission and simulated links cannot navigate. No real email sending, credential capture, or outbound campaign mechanism was found. CSV formula handling is tracked above.
- **SSRF/uploads/path traversal:** No application upload field, arbitrary URL fetch, general URL preview, or path-based file access was found. Lab URL fields are fictional-domain validated. No SSRF or traversal sink was confirmed.
- **Secrets/deployment:** `config/settings.py` reads secrets from environment or `.env`; `.env` is ignored and untracked in this checkout. Secret values were not displayed or included here. Production branches require a secret key, allowed hosts, Redis URL, and mail configuration; secure cookies, HTTPS redirect, and HSTS are conditional on `DEBUG=False`. Deployment proxy configuration was not available for review.
- **Redis/Celery:** Redis is configured only as the non-debug shared cache. No Celery worker/broker configuration or task serialization exists in this repository.

## Requested tools

- `python manage.py check --deploy`: **Ran locally.** It reported five warnings in the current local configuration: DEBUG is enabled and HSTS, HTTPS redirect, secure session cookie, and secure CSRF cookie are disabled. The source settings turn those controls on when `DEBUG=False`; this result describes the local environment and does not validate a production deployment.
- **Bandit:** Installed in the local virtual environment, but the recursive invocation did not complete during this review window, so no result is claimed.
- **Semgrep:** Installed, but invocation failed during certificate-store initialization (`CertOpenSystemStore returned NULL`). No scan result is claimed.
- **pip-audit:** Installed. A vulnerability database query would contact an external service, which the review rules prohibit; it was not run against a remote vulnerability service. No dependency audit result is claimed.
- **gitleaks:** Not installed or available on PATH. No history scan result is claimed. `.env` is ignored and untracked; no secret contents were read or printed.

## Not checked and follow-up hardening

Not checked: a real PostgreSQL deployment, production proxy/TLS and Redis network exposure, a configured mail provider, production access logs and monitoring, dependency vulnerability state from an external database, full Git-history secret scanning, and runtime behavior under concurrent production load. No live system was contacted and no real email was sent.

Follow-up actions, in priority order:

1. Add regression coverage for CSV formula prefixes, lab-attempt limits, and identical signup responses.
2. Complete dependency and source scanning in an approved offline/local tool configuration, then resolve verified findings.
3. Validate the real deployment configuration separately, especially database, proxy trust, Redis access, TLS, and mail provider boundaries.

No tests were run. The application changes are ready for review.
