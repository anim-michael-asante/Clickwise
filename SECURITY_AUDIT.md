# Clickwise Security Audit

**Date:** 2027-01-01  
**Scope:** Local source review and local Django test/check commands only. No real accounts, external targets, email services, or production systems were used. No secrets or database contents were read or printed. No application code or schema was changed.

## Scan results

| Check | Result |
|---|---|
| `python manage.py test` | **Passed:** 145 tests, temporary SQLite test database, 60.571 seconds. Django test system check reported no issues. |
| `python manage.py check --deploy` | **Passed with no warnings** using `DEBUG=false`, synthetic local-only secret, localhost allowed hosts, loopback Redis URL, and a non-routable example sender configuration. No connection to Redis or SMTP was made. |
| `bandit -r accounts config game learn` | **Not run:** `bandit` is not installed/on PATH. |
| `pip-audit -r requirements.txt` | **Not run:** `pip-audit` is not installed/on PATH. Dependency advisories are therefore unverified in this audit. |
| Semgrep (Django, Python, OWASP Top 10, secrets) | **Not run:** `semgrep` is not installed/on PATH. |
| Gitleaks working tree and Git history | **Not run:** `gitleaks` is not installed/on PATH. Secret scanning is unverified. |

Missing tools were not installed because the audit rules prohibit adding dependencies without approval. No scanner is reported as passing.

## Confirmed findings

### CW-01 — Workspace admin can claim an unassigned account and redirect its password reset

- **Severity:** Medium — CVSS v3.1 **6.5** (`AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:N`)
- **CWE:** CWE-266 — Incorrect Privilege Assignment
- **OWASP:** A01:2021 Broken Access Control
- **Locations:** `game/forms.py:82-96` (global unassigned-account queryset); `game/views.py:921-946` (tenant admin attaches selected account); `game/forms.py:153-168` (email edit and save); `game/views.py:1436-1480` (tenant-scoped edit route); `accounts/views.py:123-160` (password reset sent to account email).
- **Evidence:** The attach form selects every active non-staff/non-superuser user with no membership in any organization. It does not require proof of account ownership or user consent. A workspace admin can attach a selected account to their organization. The participant edit route then allows that admin to replace the account email with an address they control. Password reset uses the changed email. The edit route is properly scoped to the admin’s organization, but that scoping does not authorize claiming a user who has not joined that organization.
- **Local reproduction with synthetic data:** Create a regular self-registered user with no `OrganizationMembership`, and a staff user with an active admin membership in a different organization. As the admin, POST that user’s ID to `/dashboard/users/attach/`; then POST an admin-controlled unique email to `/dashboard/participants/<user_id>/edit/`. Request a password reset for the changed email and observe the local console email backend’s reset message. No real email is sent.
- **Impact:** Any workspace admin can take over an unassigned user account, read that account’s workspace data after attachment, and set its password through the reset flow. The global account picker also exposes usernames and names of unassigned users to tenant admins.
- **Proposed fix:** Do not let a tenant admin claim arbitrary existing accounts. Require an owner-initiated, expiring, single-use invitation or verified consent before attachment; preserve email ownership verification before changing the reset destination. Scope any account picker to a tenant-approved invitation flow. Add regression tests for cross-tenant/unaffiliated attachment and email changes.

## Suspected findings / runtime-dependent risks

### CW-02 — Concurrent submissions can overwrite a completed lab result

- **Severity:** Medium — CVSS v3.1 **4.3** (`AV:N/AC:L/PR:L/UI:N/S:U/C:N/I:L/A:N`)
- **CWE:** CWE-362 — Concurrent Execution using Shared Resource with Improper Synchronization
- **OWASP:** A04:2021 Insecure Design
- **Location:** `learn/views.py:374-415`.
- **Evidence:** The view reads an in-progress `LabAttempt` before entering the transaction, then saves completion fields without locking/rechecking that the row is still in progress. Two concurrent requests may both pass the initial lookup; on a database with row-level concurrent writers, the later stale model save can replace the verdict, selected flags, score, and outcome values written by the first request. The unique scored-attempt constraint limits duplicate scored rows, but it does not make the update of this existing row conditional on its status.
- **Local reproduction:** Not reproduced. The configured local database is SQLite, and this race depends on database concurrency behavior. Reproduction should use two synchronized requests against a production-like PostgreSQL database after one is configured; no PostgreSQL database was accessed in this audit.
- **Impact:** A participant may submit conflicting answers in parallel and change the final saved score/result or reported flag outcomes for that lab.
- **Proposed fix:** Lock and re-read the attempt inside the transaction, reject it unless still in progress, and make completion a conditional state transition. Add a concurrency regression test using the supported deployment database.

### CW-03 — Maintenance enforcement fails open when its state lookup raises

- **Severity:** Low — CVSS v3.1 **3.7** (`AV:N/AC:H/PR:N/UI:N/S:U/C:N/I:N/A:L`)
- **CWE:** CWE-636 — Not Failing Securely (Failing Open)
- **OWASP:** A05:2021 Security Misconfiguration
- **Location:** `maintenance/middleware.py:18-25`.
- **Evidence:** If `get_current_window()` raises, the middleware logs the exception and immediately processes the request. During an active maintenance window, a cache/database failure can therefore let participants access the application instead of receiving the maintenance response. This is an observed fail-open implementation; no runtime outage was induced.
- **Local reproduction:** Not induced. In a local test with a synthetic active maintenance window, patch `maintenance.middleware.get_current_window` to raise and request a participant route; the middleware will continue to the view.
- **Impact:** Maintenance mode cannot reliably restrict access during a state-store failure. Whether this is a security incident or an operational availability tradeoff depends on the intended outage behavior.
- **Proposed fix:** Decide and document fail-open/fail-closed behavior. If maintenance mode is a security boundary, fail closed for participant routes while retaining an explicit, narrowly scoped admin recovery path. Add middleware tests for state-store failures.

### CW-04 — Lab submission throttling is non-atomic

- **Severity:** Low — CVSS v3.1 **3.1** (`AV:N/AC:H/PR:L/UI:N/S:U/C:N/I:N/A:L`)
- **CWE:** CWE-362 — Concurrent Execution using Shared Resource with Improper Synchronization
- **OWASP:** A04:2021 Insecure Design
- **Location:** `learn/views.py:377-382`.
- **Evidence:** The submission counter uses separate cache `get` and `set` calls. Concurrent requests can observe the same count and overwrite increments, so the twelve-per-minute threshold is not strict. Production settings use Redis, while debug mode uses per-process local memory. No rate limit was found on team join-code attempts; the code space is 16 alphanumeric characters, which reduces practical guessing feasibility but does not bound request volume.
- **Local reproduction:** Not reproduced under concurrency. Source inspection confirms the non-atomic increment sequence. No brute-force traffic was generated.
- **Impact:** Parallel submissions can exceed the intended per-user/per-lab request threshold, increasing application load. Database constraints still prevent a participant from earning multiple scored rows for the same lab.
- **Proposed fix:** Use an atomic Redis increment with expiry and add a separate bounded join-code attempt limit. Ensure the configured production proxy replaces untrusted forwarded IP headers before Django receives requests.

## Controls reviewed and found safe in the inspected paths

- **Tenant object access:** Dashboard participant updates/deletes, team edits, join-code resets, schedule management, report exports and filters, report activity detail, and participant lab results were inspected. Workspace object queries are scoped to the selected organization; report access requires staff plus an active admin membership, and cross-workspace report selection is limited to superusers. No direct cross-tenant IDOR was confirmed in these inspected handlers.
- **Roles and admin:** Workspace views require `is_staff` and the relevant admin membership for organization operations. Maintenance controls require superuser. Learning library content and attempt administration are superuser-only. Workspace creation does not grant superuser status. The account-claim finding above is the exception to the otherwise scoped participant management flow.
- **Model validation:** Write forms/services reviewed for workspace, team, schedule, maintenance, and learning-lab imports call `full_clean()` where cross-object model rules apply. The inspected team membership creation path derives both objects from the same organization. Django `save()` itself does not call `full_clean()`; direct ORM/admin paths still need their existing form/service validation.
- **Authentication and abuse controls:** Django CSRF middleware is enabled; logout is POST-only; Axes limits login failures. Signup and password-reset throttles key off `REMOTE_ADDR`, not untrusted `X-Forwarded-For`, and fail closed if their cache operation errors. Production uses shared Redis; local-memory cache is restricted to debug mode. The maintenance-state failure behavior is CW-03.
- **Password recovery:** Reset responses are generic, links use Django’s single-use token flow and one-hour timeout, and reset requests are IP-rate-limited. CW-01 lets a tenant admin change an attached user’s reset destination.
- **Injection, XSS, and exports:** Lab HTML is sanitized with an allow-list, stripped of attributes and active content, and embedded in a sandboxed iframe without script permission. Dynamic template output is autoescaped in inspected player/report templates. CSV output prefixes formula-leading text, including after leading whitespace; numeric values remain numeric. The PDF renderer escapes PDF string delimiters and normalizes line breaks. No user-controlled simulated credential input or credential-submission route was found; the inspected lab UI submits only verdict and red-flag selections.
- **Game integrity:** Practice answers are server-scored, scoped to the active user’s persisted round and organization, and protected by unique attempt constraints. Correct lab verdicts are shown only after submission. Lab difficulty unlocks are checked server-side and locked catalog items are omitted. One scored lab result per user/lab is constrained by the database. CW-02 remains a suspected concurrent state-transition issue.
- **Deployment and maintenance:** With production-like settings, Django’s deploy check was clean. Settings require explicit production secret, allowed hosts, shared Redis URL, and SMTP configuration; HTTPS redirect, secure cookies, HSTS, CSP, content-type protection, referrer policy, and frame denial are configured when debug is off. Maintenance controls are superuser-only; maintenance namespace endpoints are exempt so operators can manage maintenance while it is active. Proxy/TLS configuration and actual production headers were not available for review.
- **Demo data and logging:** `seed_reports_demo` checks `DEBUG` before creating synthetic records. No real email-sending campaign path was found. Django Axes masks usernames/IPs in the test output observed here. No production logging, monitoring, Redis exposure, PostgreSQL configuration, or external mail integration was available for inspection.

## Documentation discrepancies

- `documentation.md` says sign-up creates an account and signs the user in; the current signup view returns the generic sign-in prompt without authenticating the new account.
- `documentation.md`’s Known Limitations section says report charts/tables, PDF export, and demo report data are not implemented, while those routes, templates, and services are present in this checkout.
- `documentation.md` describes report and app behavior but does not mention the account-claim path in CW-01 or the fail-open maintenance-state behavior in CW-03.

Documentation edits are deferred to Phase 2, after approval, as requested.

## Limits

This is a local source audit, not a production penetration test. Scanner coverage is absent because the tools are unavailable. PostgreSQL concurrency, real reverse-proxy behavior, production Redis, SMTP delivery, deployment logs, and Git-history secret scanning remain unverified. No fixes were made in Phase 1.
